"""Tarefas delegadas ao Claude em segundo plano: varias ao mesmo tempo, cada uma num `claude` proprio."""
import json, os, pathlib, time, uuid
from dataclasses import asdict, dataclass, field
from PySide6.QtCore import QObject, QTimer, Signal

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
    origin: str = ""            # "" = manual; "agendado" = veio de um agendamento

    @property
    def elapsed(self) -> float:
        end = self.finished or time.time()
        return max(0.0, end - self.started) if self.started else 0.0

class TaskManager(QObject):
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
        t.session_id = (r.session_id if r else "") or t.session_id
        t.cost = r.cost_total if r else t.cost
        if r:
            r.stop(); r.deleteLater()
        self._save(); self.changed.emit(); self._pump()
        if t.status != "canceled":
            self.done.emit(t)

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
