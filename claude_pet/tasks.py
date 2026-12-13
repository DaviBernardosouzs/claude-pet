"""Tarefas delegadas ao Claude em segundo plano: varias ao mesmo tempo, cada uma num `claude` proprio."""
import json, os, pathlib, time, uuid
from dataclasses import asdict, dataclass, field
from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, Signal

from . import gitutil
from .runner import ClaudeRunner

DATA = pathlib.Path(os.environ.get("XDG_DATA_HOME") or pathlib.Path.home() / ".local" / "share") / "claude-pet"
CONF = pathlib.Path(os.environ.get("XDG_CONFIG_HOME") or pathlib.Path.home() / ".config") / "claude-pet"
MAX_PARALLEL = 3

DEFAULT_TEMPLATES = [
    {"label": "Revisar o que mudou (git)", "prompt": "Rode git status e git diff e revise as mudanças: aponte bugs, riscos e o que falta testar. Não altere nada."},
    {"label": "Rodar testes e consertar", "prompt": "Rode os testes deste projeto. Se algo falhar, ache a causa raiz e corrija com a menor mudança possível; rode de novo para confirmar."},
    {"label": "Explicar este projeto", "prompt": "Explique este projeto em até 10 linhas: o que é, como roda e onde fica cada parte importante."},
    {"label": "Resumo do dia", "prompt": "Olhe os commits e arquivos modificados hoje neste projeto e escreva um resumo curto do que foi feito e do que ficou pendente."},
    {"label": "Revisão de segurança", "prompt": "Faça uma revisão de segurança rápida do código (segredos expostos, injeção, permissões) e liste os achados por gravidade. Não altere nada."},
    {"label": "Achar código morto", "prompt": "Procure código morto, dependências sem uso e duplicações neste projeto e liste o que dá para remover com segurança. Não altere nada."},
]

COMMIT_PROMPT = ("Escreva UMA única linha de mensagem de commit no padrão Conventional Commits, em português, com no máximo 60 caracteres, "
                 "no formato tipo(escopo opcional): descrição no presente, sem ponto final e sem aspas. Tipos: feat, fix, docs, refactor, test, chore. "
                 "Responda SOMENTE com a linha.\n\nPedido que o agente recebeu:\n{ask}\n\nArquivos mudados:\n{files}")

def clean_subject(text: str, fallback: str) -> str:
    """Primeira linha util da resposta do modelo, sem aspas, crases nem prefixos; cai no fallback se vier vazia ou absurda."""
    for line in (text or "").splitlines():
        l = line.strip().strip("`\"'*# ").strip()
        for pre in ("mensagem:", "commit:", "message:"):
            if l.lower().startswith(pre):
                l = l[len(pre):].strip().strip("`\"'*# ").strip()
        if l:
            return l[:72] if len(l) >= 5 else fallback
    return fallback

def templates() -> list:
    f = CONF / "prompts.json"
    try:
        data = json.loads(f.read_text())
        if isinstance(data, list) and data:
            return [t for t in data if isinstance(t, dict) and t.get("label") and t.get("prompt")]
    except (OSError, ValueError):
        pass
    try:
        CONF.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(DEFAULT_TEMPLATES, ensure_ascii=False, indent=2) + "\n")   # modelos editaveis pelo usuario
    except OSError:
        pass
    return DEFAULT_TEMPLATES

@dataclass
class Task:
    id: str
    title: str
    prompt: str
    cwd: str
    project: str
    status: str = "queued"        # queued | running | waiting | done | failed | canceled
    session_id: str = ""
    started: float = 0.0
    finished: float = 0.0
    result: str = ""
    tools: int = 0
    cost: float = 0.0
    model: str = ""
    before: str = ""            # foto da arvore de trabalho ao iniciar
    after: str = ""             # foto ao terminar
    changes: list = field(default_factory=list)   # [{path,status,add,del,sensitive}] feitas pelo agente
    overlap: bool = False        # outro agente mexeu na mesma pasta ao mesmo tempo
    committed: str = ""          # sha do commit feito pelo pet
    origin: str = ""            # "" = manual; "agendado" = veio de um agendamento

    @property
    def stat(self) -> tuple:
        return len(self.changes), sum(c.get("add", 0) for c in self.changes), sum(c.get("del", 0) for c in self.changes)

    @property
    def elapsed(self) -> float:
        end = self.finished or time.time()
        return max(0.0, end - self.started) if self.started else 0.0

class LocalAsk:
    """Pedido de confirmacao feito pelo proprio pet (usa a mesma caixa Sim/Nao)."""
    chat = False

    def __init__(self, id_, on_answer):
        self.id, self.done, self._cb = id_, False, on_answer

    def answer(self, decision: str):
        if not self.done:
            self.done = True; self._cb(decision)

class TaskManager(QObject):
    notice = Signal(str)
    changed = Signal()
    permission = Signal(dict, object)     # msg para a caixa Sim/Nao, handle
    permission_gone = Signal(str)
    done = Signal(object)                 # Task terminada (done/failed)

    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.tasks: list[Task] = []
        self._runners: dict[str, ClaudeRunner] = {}
        self._text: dict[str, list] = {}
        self._load()
        QTimer(self, interval=1000, timeout=lambda: self.running and self.changed.emit()).start()

    # ---- persistencia
    def _load(self):
        try:
            for d in json.loads((DATA / "tasks.json").read_text()):
                t = Task(**d)
                if t.status in ("queued", "running", "waiting"):
                    t.status = "failed"; t.result = t.result or "Interrompida: o claude-pet foi fechado."; t.finished = t.finished or time.time()
                self.tasks.append(t)
        except (OSError, ValueError, TypeError):
            pass

    def _save(self):
        try:
            DATA.mkdir(parents=True, exist_ok=True)
            (DATA / "tasks.json").write_text(json.dumps([asdict(t) for t in self.tasks[-80:]], ensure_ascii=False))
        except OSError:
            pass

    @property
    def running(self) -> list:
        return [t for t in self.tasks if t.status in ("running", "waiting")]

    def today_cost(self) -> float:
        import datetime as dt
        d0 = dt.datetime.combine(dt.date.today(), dt.time()).timestamp()
        return sum(t.cost for t in self.tasks if t.finished >= d0)

    def today_stats(self):
        import datetime as dt
        d0 = dt.datetime.combine(dt.date.today(), dt.time()).timestamp()
        ok = [t for t in self.tasks if t.status == "done" and t.finished >= d0]
        return len(ok), sum(t.elapsed for t in ok)

    # ---- ciclo de vida
    def add(self, prompt: str, cwd: str, model: str = "", title: str = "", origin: str = "") -> Task:
        prompt = prompt.strip()
        title = title or " ".join(prompt.split())[:70]
        t = Task(id=uuid.uuid4().hex[:10], title=title, prompt=prompt, cwd=cwd,
                 project=os.path.basename(cwd.rstrip("/")) or cwd, model=model, origin=origin)
        self.tasks.append(t)
        self._pump()
        return t

    def _pump(self):
        slots = MAX_PARALLEL - len(self.running)
        for t in [t for t in self.tasks if t.status == "queued"][:max(slots, 0)]:
            self._launch(t)
        self._save(); self.changed.emit()

    def _launch(self, t: Task):
        r = ClaudeRunner(t.cwd)
        st = self.settings
        r.model, r.chrome, r.mode = (t.model or st.model), st.chrome, st.perm_mode
        self._runners[t.id] = r; self._text[t.id] = []
        r.delta.connect(lambda s, i=t.id: self._text[i].append(s))
        r.tool.connect(lambda _x, t=t: (setattr(t, "tools", t.tools + 1), self.changed.emit()))
        r.permission.connect(lambda msg, h, t=t: self._on_permission(t, msg, h))
        r.permission_gone.connect(self.permission_gone)
        r.finished.connect(lambda ok, t=t: self._on_finished(t, ok))
        t.before = gitutil.snapshot(t.cwd)
        top = gitutil.toplevel(t.cwd) if t.before else ""
        if top:
            for o in self.running:
                if o.id != t.id and o.before and gitutil.toplevel(o.cwd) == top:
                    t.overlap = o.overlap = True
        t.status = "running"; t.started = time.time()
        r.ask(t.prompt)

    def _on_permission(self, t: Task, msg: dict, handle):
        t.status = "waiting"; self.changed.emit()
        orig = handle.answer
        def answered(decision, orig=orig, t=t):
            orig(decision)
            if t.status == "waiting":
                t.status = "running"; self.changed.emit()
        handle.answer = answered
        msg = dict(msg); msg["cwd"] = f"{t.project} · tarefa"
        self.permission.emit(msg, handle)

    def _on_finished(self, t: Task, ok: bool):
        r = self._runners.pop(t.id, None)
        text = "".join(self._text.pop(t.id, [])).strip()
        if t.status == "canceled":
            pass
        else:
            t.status = "done" if ok else "failed"
        t.finished = time.time(); t.result = text[-4000:]
        if t.before:
            t.after = gitutil.snapshot(t.cwd)
            t.changes = gitutil.changes(t.cwd, t.before, t.after)[:200]
        t.session_id = (r.session_id if r else "") or t.session_id
        t.cost = r.cost_total if r else t.cost
        if r:
            r.stop(); r.deleteLater()
        self._save(); self.changed.emit(); self._pump()
        if t.status != "canceled":
            self.done.emit(t)

    # ---- resultado que da para aprovar
    def commit_message(self, t: Task, subject: str = "") -> str:
        title = subject or t.title.replace("⏱ ", "").strip()[:68]
        files = [c for c in t.changes if not c.get("sensitive")]
        body = "\n".join(f"- {c['path']}" for c in files[:15]) + (f"\n- … e mais {len(files) - 15}" if len(files) > 15 else "")
        return f"{title}\n\n{body}\n\nCo-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"

    def request_commit(self, t: Task):
        """Escreve a mensagem (Haiku, uma linha), pede confirmacao na caixa Sim/Nao e so entao commita os arquivos do agente."""
        files = [c for c in t.changes if not c.get("sensitive")]
        skipped = [c["path"] for c in t.changes if c.get("sensitive")]
        if not files:
            self.notice.emit("Nada seguro para commitar" + (f" (ignorados: {', '.join(skipped[:3])})" if skipped else "")); return
        self.notice.emit("Preparando a mensagem do commit…")
        listing = "\n".join(f"{c['status']} {c['path']} (+{c['add']} −{c['del']})" for c in files[:25])
        p = QProcess(self)
        env = QProcessEnvironment.systemEnvironment(); env.insert("CLAUDE_PET_CHILD", "1"); p.setProcessEnvironment(env); p.setWorkingDirectory(t.cwd)
        def done(code, _s, p=p):
            try:
                out = bytes(p.readAllStandardOutput()).decode("utf-8", "replace") if code == 0 else ""
                p.deleteLater()
            except RuntimeError:
                return
            self._confirm_commit(t, files, skipped, clean_subject(out, t.title.replace("⏱ ", "").strip()[:68]))
        p.finished.connect(done)
        p.start("claude", ["-p", COMMIT_PROMPT.format(ask=t.prompt[:400], files=listing), "--model", "haiku", "--no-chrome", "--tools", "",
                           "--no-session-persistence", "--output-format", "text"])
        p.closeWriteChannel()

    def _confirm_commit(self, t: Task, files: list, skipped: list, subject: str):
        msg = self.commit_message(t, subject)
        def answered(decision, t=t, files=files, msg=msg):
            if decision != "allow":
                return
            ok, info = gitutil.commit(t.cwd, [c["path"] for c in files], msg)
            if ok:
                t.committed = info; self._save(); self.changed.emit(); self.notice.emit(f"Commit {info} criado em {t.project}")
            else:
                self.notice.emit("Não consegui commitar: " + info)
        detail = subject + ("  ·  ignorados por segurança: " + ", ".join(skipped[:3]) if skipped else "")
        self.permission.emit({"question": f"Commitar {len(files)} arquivo{'s' if len(files) != 1 else ''} em {t.project}?", "detail": detail,
                              "danger": False, "cwd": f"{t.project} · commit", "id": "commit-" + t.id}, LocalAsk("commit-" + t.id, answered))

    def cancel(self, task_id: str):
        t = next((x for x in self.tasks if x.id == task_id), None)
        if not t:
            return
        if t.status == "queued":
            t.status = "canceled"; t.finished = time.time()
        elif t.status in ("running", "waiting"):
            t.status = "canceled"
            r = self._runners.get(t.id)
            if r:
                r.cancel()
        self._save(); self.changed.emit()

    def remove(self, task_id: str):
        self.cancel(task_id)
        self.tasks = [x for x in self.tasks if x.id != task_id or x.status in ("running", "waiting")]
        self._save(); self.changed.emit()

    def clear_finished(self) -> list:
        gone = [x for x in self.tasks if x.status not in ("queued", "running", "waiting")]
        self.tasks = [x for x in self.tasks if x.status in ("queued", "running", "waiting")]
        self._save(); self.changed.emit()
        return gone

    def restore(self, items: list):
        """Desfazer remocao: devolve tarefas ja terminadas para a lista."""
        for t in items:
            if all(x.id != t.id for x in self.tasks):
                self.tasks.append(t)
        self.tasks.sort(key=lambda x: x.started or 0)
        self._save(); self.changed.emit()

    def shutdown(self):
        for r in list(self._runners.values()):
            r.stop()
