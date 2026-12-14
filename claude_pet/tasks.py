"""Tarefas delegadas ao Claude em segundo plano: varias ao mesmo tempo, cada uma num `claude` proprio."""
import json, os, pathlib, time, uuid
from dataclasses import asdict, dataclass, field
from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, Signal

from . import gitutil, llm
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

HEAVY = ("arquitet", "refator", "migra", "segurança", "seguranca", "performance", "otimiz", "debug", "concorrên", "concorren", "design", "projet")

def route_model(prompt: str) -> str:
    """Modelo automatico: pedidos curtos e simples vao para o Haiku (bem mais barato); o resto segue o padrao do Claude Code."""
    low = prompt.lower()
    if len(prompt) <= 240 and prompt.count("\n") <= 3 and not any(k in low for k in HEAVY):
        return "haiku"
    return ""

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
        data = json.loads(f.read_text(encoding="utf-8"))
        if isinstance(data, list) and data:
            return [t for t in data if isinstance(t, dict) and t.get("label") and t.get("prompt")]
    except (OSError, ValueError):
        pass
    try:
        CONF.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(DEFAULT_TEMPLATES, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")   # modelos editaveis pelo usuario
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
    isolate: bool = False        # roda numa copia isolada (git worktree) para nao pisar em outro agente
    origin_cwd: str = ""         # pasta original do projeto (cwd passa a ser a copia isolada)
    worktree: str = ""
    branch: str = ""
    merged: str = ""             # branch em que foi mesclado
    reviewed: bool = False       # dispensado da caixa de revisao
    max_minutes: int = 0         # 0 = sem limite
    max_cost: float = 0.0        # US$; 0 = sem limite
    note: str = ""               # por que terminou (limite estourado, etc.)
    priority: int = 0            # 1 = passa na frente na fila
    deps: list = field(default_factory=list)        # ids de tarefas que precisam terminar bem antes desta
    max_retries: int = 0         # tentativas extras se falhar
    attempts: int = 0            # quantas vezes ja rodou
    idle_only: bool = False      # so roda enquanto voce esta parado; pausa quando voce volta
    paused: bool = False
    reverted: str = ""           # preenchido quando voce desfez o que o agente fez
    review: str = ""             # parecer do revisor barato (Haiku), se pedido
    pr_url: str = ""            # PR aberto no GitHub pelo pet

    @property
    def stat(self) -> tuple:
        return len(self.changes), sum(c.get("add", 0) for c in self.changes), sum(c.get("del", 0) for c in self.changes)

    @property
    def repo_cwd(self) -> str:
        """Onde rodar comandos git deste resultado: a copia isolada, ou o projeto se ela ja foi removida (as fotos ficam no mesmo repositorio)."""
        return self.cwd if os.path.isdir(self.cwd) else (self.origin_cwd or self.cwd)

    @property
    def pending_review(self) -> bool:
        """Terminou com mudancas que ninguem commitou, mesclou nem dispensou."""
        return self.status == "done" and bool(self.changes) and not self.committed and not self.merged and not self.reviewed

    @property
    def elapsed(self) -> float:
        end = self.finished or time.time()
        return max(0.0, end - self.started) if self.started else 0.0

LOCKFILES = ("package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "uv.lock", "Cargo.lock", "Gemfile.lock", "composer.lock", "go.sum")

def risk_flags(t: Task) -> list:
    """Alertas locais (sem gastar tokens) sobre o que o agente mudou, para voce olhar antes de aprovar."""
    out = []
    sens = [c["path"] for c in t.changes if c.get("sensitive")]
    if sens:
        out.append("mexeu em arquivo sensível: " + ", ".join(sens[:2]))
    dele = [c["path"] for c in t.changes if c.get("status") == "D"]
    if dele:
        out.append(f"apagou {len(dele)} arquivo{'s' if len(dele) != 1 else ''}")
    n = sum(c.get("add", 0) + c.get("del", 0) for c in t.changes)
    if n > 800:
        out.append(f"mudança grande ({n} linhas)")
    locks = [c["path"] for c in t.changes if os.path.basename(c["path"]) in LOCKFILES]
    if locks:
        out.append("mudou dependências (" + os.path.basename(locks[0]) + ")")
    if any("test" in c["path"].lower() and c.get("status") == "D" for c in t.changes):
        out.append("apagou testes")
    return out

REVIEW_PROMPT = ("Você é um revisor de código rigoroso e breve. Abaixo está o pedido que um agente recebeu e o diff que ele produziu. "
                 "Responda em português com NO MÁXIMO 4 linhas. Se estiver tudo certo, responda só «OK: » e uma frase. "
                 "Se houver problemas, cada linha começa com «RISCO: » e diz o arquivo e o problema (bug, segredo exposto, teste quebrado, mudança fora do pedido). "
                 "Não elogie e não repita o diff.\n\nPEDIDO:\n{ask}\n\nDIFF:\n{diff}")

def shutil_which_git() -> bool:
    import shutil
    return shutil.which("git") is not None

def over_limit(t: Task, cost: float) -> str:
    """Texto do motivo se o agente passou do limite de tempo ou de custo; '' se esta dentro."""
    if t.max_minutes and t.elapsed > t.max_minutes * 60:
        return f"passou do limite de {t.max_minutes} min"
    if t.max_cost and cost >= t.max_cost:
        return f"passou do limite de US$ {t.max_cost:.2f}"
    return ""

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
        QTimer(self, interval=1000, timeout=self._tick).start()

    def _tick(self):
        """Uma vez por segundo: atualiza a tela e confere os limites de tempo e custo de cada agente."""
        self._idle_watch()
        for t in list(self.running):
            r = self._runners.get(t.id)
            why = over_limit(t, r.cost_total if r else t.cost)
            if why:
                t.note = why; self.cancel(t.id); self.notice.emit(f"Agente «{t.title[:40]}» parado: {why}")
        if self.running:
            self.changed.emit()

    def _idle_watch(self):
        """Agentes 'so quando eu estiver parado': pausa quando voce volta (SIGSTOP) e retoma quando voce para de novo (SIGCONT). So em Linux/macOS."""
        import signal
        idle_tasks = [t for t in self.running if t.idle_only]
        waiting = [t for t in self.tasks if t.status == "queued" and t.idle_only]
        if not (idle_tasks or waiting) or not hasattr(signal, "SIGSTOP"):
            return
        from . import idle
        if getattr(self, "_idle_at", 0) > time.time() - 5:
            return
        self._idle_at = time.time(); sec = idle.seconds(); need = float(getattr(self.settings, "idle_min", 2)) * 60
        for t in idle_tasks:
            r = self._runners.get(t.id); pid = r.pid() if r else 0
            if not pid or sec is None:
                continue
            if sec < 10 and not t.paused:                       # voce voltou
                os.kill(pid, signal.SIGSTOP); t.paused = True; t.note = "pausado: você voltou ao computador"; self.changed.emit()
            elif sec >= need and t.paused:                      # parou de novo
                os.kill(pid, signal.SIGCONT); t.paused = False; t.note = ""; self.changed.emit()
        if waiting:
            self._pump()

    # ---- persistencia
    def _load(self):
        try:
            for d in json.loads((DATA / "tasks.json").read_text(encoding="utf-8")):
                t = Task(**d)
                if t.status in ("queued", "running", "waiting"):
                    t.status = "failed"; t.result = t.result or "Interrompida: o claude-pet foi fechado."; t.finished = t.finished or time.time()
                self.tasks.append(t)
        except (OSError, ValueError, TypeError):
            pass

    def _save(self):
        try:
            DATA.mkdir(parents=True, exist_ok=True)
            (DATA / "tasks.json").write_text(json.dumps([asdict(t) for t in self.tasks[-80:]], ensure_ascii=False), encoding="utf-8")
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
    def add(self, prompt: str, cwd: str, model: str = "", title: str = "", origin: str = "", isolate: bool = False, max_minutes: int = 0, max_cost: float = 0.0,
            priority: int = 0, deps: list = None, max_retries: int = 0, idle_only: bool = False) -> Task:
        prompt = prompt.strip()
        title = title or " ".join(prompt.split())[:70]
        if model == "auto":
            model = route_model(prompt)
        t = Task(id=uuid.uuid4().hex[:10], title=title, prompt=prompt, cwd=cwd, origin_cwd=cwd,
                 project=os.path.basename(cwd.rstrip("/")) or cwd, model=model, origin=origin, isolate=isolate, max_minutes=max_minutes, max_cost=max_cost,
                 priority=priority, deps=list(deps or []), max_retries=max_retries, idle_only=idle_only)
        self.tasks.append(t)
        self._pump()
        return t

    def dep_state(self, t: Task) -> str:
        """'ok' (pode rodar) | 'wait' (alguma dependencia ainda nao terminou) | 'broken' (uma dependencia falhou ou foi cancelada)."""
        byid = {x.id: x for x in self.tasks}
        state = "ok"
        for d in t.deps:
            x = byid.get(d)
            if x is None or x.status in ("failed", "canceled"):
                return "broken"
            if x.status != "done":
                state = "wait"
        return state

    def _pump(self):
        for t in [t for t in self.tasks if t.status == "queued" and t.deps]:        # dependencia quebrada: nao adianta esperar
            if self.dep_state(t) == "broken":
                t.status, t.finished, t.note = "canceled", time.time(), "cancelada: uma tarefa da qual dependia falhou"
        slots = MAX_PARALLEL - len(self.running)
        ready = [t for t in self.tasks if t.status == "queued" and self.dep_state(t) == "ok"]
        if any(t.idle_only for t in ready):
            from . import idle
            sec = idle.seconds(); need = float(getattr(self.settings, "idle_min", 2)) * 60
            ready = [t for t in ready if not t.idle_only or (sec is not None and sec >= need)]
        ready.sort(key=lambda t: -t.priority)                                          # sort estavel: dentro da mesma prioridade, ordem de chegada
        for t in ready[:max(slots, 0)]:
            self._launch(t)
        self._save(); self.changed.emit()

    def _isolate(self, t: Task):
        """Se outro agente ja mexe neste repositorio (ou voce pediu), roda numa copia isolada (git worktree)."""
        if t.worktree and os.path.isdir(t.worktree):
            return                                               # nova tentativa: reaproveita a copia isolada
        top = gitutil.toplevel(t.cwd)
        if not top or not shutil_which_git():
            return
        busy = any(o.id != t.id and gitutil.toplevel(o.origin_cwd or o.cwd) == top and o.status in ("running", "waiting") for o in self.tasks)
        if not (t.isolate or (busy and getattr(self.settings, "auto_isolate", True))):
            return
        wt = str(DATA / "worktrees" / f"{os.path.basename(top)}-{t.id}"); branch = f"claude-pet/{t.id}"
        ok, info = gitutil.worktree_add(top, wt, branch)
        if not ok:
            t.note = "Não consegui criar a cópia isolada (" + info[:80] + "); rodou no projeto."; return
        rel = os.path.relpath(t.cwd, top)
        t.origin_cwd = t.cwd; t.worktree, t.branch, t.isolate = wt, branch, True
        t.cwd = wt if rel == "." else os.path.join(wt, rel)

    def _launch(self, t: Task):
        from . import decisions, profiles
        self._isolate(t)
        st = self.settings; pc = t.origin_cwd or t.cwd                         # o perfil e do projeto de verdade, nao da copia isolada
        r = ClaudeRunner(t.cwd); r.mcp_off = list(profiles.get_pref(st, pc, "mcp_off") or []); r.prompt = "\n\n".join(x for x in (profiles.prompt_of(pc), decisions.block(pc) if getattr(st, "use_decisions", True) else "") if x)
        r.model, r.chrome, r.mode = (t.model or profiles.get_pref(st, pc, "model")), profiles.get_pref(st, pc, "chrome"), profiles.get_pref(st, pc, "perm_mode")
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
        t.paused = False
        if t.status == "failed" and t.attempts < t.max_retries:                      # tenta de novo (so falha de verdade, nunca cancelada nem limite)
            t.attempts += 1; t.status, t.finished, t.note = "queued", 0.0, f"tentativa {t.attempts + 1} de {t.max_retries + 1}"
            if r:
                r.stop(); r.deleteLater()
            self._save(); self.changed.emit(); self._pump(); return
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
            if t.status == "done" and t.changes and getattr(self.settings, "auto_review", False):
                self.request_review(t)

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
        llm.quick(self, "mensagem-de-commit", COMMIT_PROMPT.format(ask=t.prompt[:400], files=listing),
                  lambda out, t=t, files=files, skipped=skipped: self._confirm_commit(t, files, skipped, clean_subject(out, t.title.replace("⏱ ", "").strip()[:68])))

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

    # ---- copia isolada (git worktree): mesclar ou descartar
    def request_merge(self, t: Task):
        """Commita o que o agente fez na branch dele e mescla na branch atual do projeto, depois de voce confirmar."""
        if not t.worktree or t.merged or not os.path.isdir(t.worktree):
            self.notice.emit("Esta tarefa não tem uma cópia isolada para mesclar."); return
        top = gitutil.toplevel(t.origin_cwd)
        safe = [p for p in gitutil.uncommitted(t.worktree) if not gitutil.is_sensitive(p)]
        into = gitutil.current_branch(top) or "a branch atual"
        n = len([c for c in t.changes if not c.get("sensitive")])
        def answered(decision, t=t, top=top, safe=safe):
            if decision != "allow":
                return
            if safe:
                ok, info = gitutil.commit(t.worktree, safe, self.commit_message(t))
                if not ok:
                    self.notice.emit("Não consegui commitar na cópia isolada: " + info); return
            ok, info = gitutil.merge(top, t.branch, f"Mescla o agente: {t.title.replace('⏱ ', '')[:60]}")
            if not ok:
                self.notice.emit(f"Não mesclei ({info}). Nada foi alterado no projeto; a branch {t.branch} continua guardada."); return
            t.merged, t.reviewed = info, True
            if not gitutil.uncommitted(t.worktree):                      # sobrou so o que e sensivel? entao mantem a copia
                gitutil.worktree_remove(top, t.worktree, t.branch)
            self._save(); self.changed.emit(); self.notice.emit(f"Mesclado em {info}")
        self.permission.emit({"question": f"Mesclar o trabalho do agente em {into}?", "detail": f"{n} arquivo{'s' if n != 1 else ''} · branch {t.branch}",
                              "danger": False, "cwd": f"{t.project} · mesclar", "id": "merge-" + t.id}, LocalAsk("merge-" + t.id, answered))

    def request_discard(self, t: Task):
        """Apaga a copia isolada e a branch (o trabalho do agente se perde), depois de confirmar."""
        if not t.worktree or not os.path.isdir(t.worktree):
            return
        def answered(decision, t=t):
            if decision != "allow":
                return
            gitutil.worktree_remove(gitutil.toplevel(t.origin_cwd), t.worktree, t.branch)
            t.reviewed, t.note = True, "copia isolada descartada"; self._save(); self.changed.emit(); self.notice.emit("Cópia isolada descartada")
        self.permission.emit({"question": "Descartar o trabalho deste agente?", "detail": f"apaga a cópia isolada e a branch {t.branch}", "danger": True,
                              "cwd": f"{t.project} · descartar", "id": "discard-" + t.id}, LocalAsk("discard-" + t.id, answered))

    # ---- desfazer e revisar
    def request_undo(self, t: Task):
        """Desfaz o que o agente fez (so o que ele mexeu e voce nao tocou depois), depois de confirmar."""
        if t.reverted or not t.before or not t.after:
            return
        cwd = t.repo_cwd
        todo, skipped = gitutil.undo_plan(cwd, t.before, t.after, t.changes)
        if not todo:
            self.notice.emit("Nada para desfazer" + (": " + "; ".join(f"{p} ({why})" for p, why in skipped[:2]) if skipped else "")); return
        def answered(decision, t=t, todo=todo, skipped=skipped):
            if decision != "allow":
                return
            ok, n, err = gitutil.undo_apply(cwd, todo)
            if not ok:
                self.notice.emit(f"Desfiz {n} e parei: {err}"); return
            t.reverted, t.reviewed = time.strftime("%H:%M"), True; self._save(); self.changed.emit()
            self.notice.emit(f"Desfeito: {n} arquivo{'s' if n != 1 else ''}" + (f" · {len(skipped)} deixado{'s' if len(skipped) != 1 else ''} como estava{'m' if len(skipped) != 1 else ''}" if skipped else ""))
        names = ", ".join(p for p, _ in todo[:3]) + (f" e mais {len(todo) - 3}" if len(todo) > 3 else "")
        detail = names + (f"  ·  não mexo em {len(skipped)} (alterados por você depois ou sensíveis)" if skipped else "")
        self.permission.emit({"question": f"Desfazer o que o agente fez em {len(todo)} arquivo{'s' if len(todo) != 1 else ''}?", "detail": detail, "danger": False,
                              "cwd": f"{t.project} · desfazer", "id": "undo-" + t.id}, LocalAsk("undo-" + t.id, answered))

    def request_pr(self, t: Task):
        """Abre um pull request no GitHub com o trabalho da copia isolada. E uma acao que sai da sua maquina: so depois do seu Sim."""
        from . import github
        if not t.worktree or not os.path.isdir(t.worktree) or t.pr_url:
            self.notice.emit("Só dá para abrir PR do trabalho de uma cópia isolada que ainda existe." if not t.pr_url else f"PR já aberto: {t.pr_url}"); return
        if not github.authed():
            self.notice.emit("O `gh` não está instalado ou logado (rode: gh auth login)."); return
        safe = [p for p in gitutil.uncommitted(t.worktree) if not gitutil.is_sensitive(p)]
        title = t.title.replace("⏱ ", "")[:70]
        def answered(decision, t=t, safe=safe, title=title):
            if decision != "allow":
                return
            if safe:
                ok, info = gitutil.commit(t.worktree, safe, self.commit_message(t))
                if not ok:
                    self.notice.emit("Não consegui commitar na cópia isolada: " + info); return
            body = (t.result[:1500] + "\n\n" if t.result else "") + "_Feito por um agente do claude-pet; revise antes de aprovar._"
            ok, out = github.pr_create(t.worktree, t.branch, title, body)
            if ok:
                t.pr_url, t.reviewed = out, True; self._save(); self.changed.emit(); self.notice.emit("PR aberto: " + out)
            else:
                self.notice.emit("Não abri o PR: " + out)
        self.permission.emit({"question": "Abrir um pull request no GitHub?", "detail": f"{title} · branch {t.branch} · envia a branch para o origin",
                              "danger": False, "cwd": f"{t.project} · GitHub", "id": "pr-" + t.id}, LocalAsk("pr-" + t.id, answered))

    def request_review(self, t: Task):
        """Pede a um revisor barato (Haiku, sem plugins) um parecer curto do diff. Gasta poucos tokens e so quando voce pede ou liga a revisao automatica."""
        if not t.changes or not t.before or not t.after:
            return
        diff = gitutil.diff_text(t.repo_cwd, t.before, t.after, limit=12000)
        t.review = "Revisando…"; self.changed.emit()
        def got(out, t=t):
            lines = [l.strip() for l in (out or "").splitlines() if l.strip()][:4]
            t.review = "\n".join(lines) if lines else "O revisor não respondeu."; self._save(); self.changed.emit()
        llm.quick(self, "revisao-do-resultado", REVIEW_PROMPT.format(ask=t.prompt[:500], diff=diff), got)

    def dismiss(self, t: Task):
        t.reviewed = True; self._save(); self.changed.emit()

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
