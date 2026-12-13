"""Agendador de agentes do pet: roda um prompt em horarios definidos (uma vez, todo dia, dias uteis ou dias da semana).

Os agendamentos do proprio Claude Code (/loop, CronCreate) so valem enquanto uma sessao esta aberta; este agendador vive no pet.
"""
import datetime as dt, json, os, pathlib, time, uuid
from dataclasses import asdict, dataclass, field
from PySide6.QtCore import QObject, QTimer, Signal

CONF = pathlib.Path(os.environ.get("XDG_CONFIG_HOME") or pathlib.Path.home() / ".config") / "claude-pet"
FILE = CONF / "schedules.json"
CATCH_UP_MIN = 360            # se o pet estava fechado na hora, ainda roda ao abrir (ate 6 h depois)
KINDS = {"once": "Uma vez", "daily": "Todo dia", "weekdays": "Dias úteis", "weekly": "Dias da semana"}
DAYS = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]

@dataclass
class Schedule:
    id: str
    name: str
    prompt: str
    cwd: str
    project: str
    kind: str = "daily"           # once | daily | weekdays | weekly
    time: str = "08:00"           # HH:MM
    date: str = ""                # AAAA-MM-DD (so para "once")
    days: list = field(default_factory=list)      # 0=seg .. 6=dom (so para "weekly")
    where: str = "pet"            # pet (aprova pela caixa Sim/Nao) | bg (claude --bg)
    model: str = ""
    max_minutes: int = 0
    max_cost: float = 0.0
    isolate: bool = False
    enabled: bool = True
    last_run: float = 0.0
    last_note: str = ""

def _hm(t: str):
    h, m = t.split(":"); return int(h), int(m)

def valid_time(t: str) -> bool:
    try:
        h, m = _hm(t); return 0 <= h < 24 and 0 <= m < 60
    except (ValueError, AttributeError):
        return False

def allowed_days(s: Schedule) -> set:
    return {"daily": set(range(7)), "weekdays": set(range(5)), "weekly": set(s.days)}.get(s.kind, set())

def prev_occurrence(s: Schedule, now: dt.datetime):
    """A ocorrencia mais recente que ja deveria ter rodado (<= agora), ou None."""
    h, m = _hm(s.time)
    if s.kind == "once":
        try:
            d = dt.datetime.fromisoformat(f"{s.date} {s.time}")
        except ValueError:
            return None
        return d if d <= now else None
    days = allowed_days(s)
    for back in range(0, 9):
        c = (now - dt.timedelta(days=back)).replace(hour=h, minute=m, second=0, microsecond=0)
        if c <= now and c.weekday() in days:
            return c
    return None

def next_occurrence(s: Schedule, now: dt.datetime):
    """A proxima ocorrencia (> agora), ou None se nao ha mais (uma vez ja executada)."""
    h, m = _hm(s.time)
    if s.kind == "once":
        try:
            d = dt.datetime.fromisoformat(f"{s.date} {s.time}")
        except ValueError:
            return None
        return d if d > now and not s.last_run else None
    days = allowed_days(s)
    if not days:
        return None
    for add in range(0, 9):
        c = (now + dt.timedelta(days=add)).replace(hour=h, minute=m, second=0, microsecond=0)
        if c > now and c.weekday() in days:
            return c
    return None

def is_due(s: Schedule, now: dt.datetime, catch_up_min: int = CATCH_UP_MIN) -> bool:
    if not s.enabled:
        return False
    p = prev_occurrence(s, now)
    if p is None or s.last_run >= p.timestamp():
        return False
    return (now - p).total_seconds() <= catch_up_min * 60

def describe(s: Schedule) -> str:
    if s.kind == "once":
        return f"uma vez · {s.date[8:10]}/{s.date[5:7]} às {s.time}"
    if s.kind == "weekly":
        return "toda " + ", ".join(DAYS[d] for d in sorted(s.days)) + f" às {s.time}"
    return f"{KINDS[s.kind].lower()} às {s.time}"

def when_text(n: dt.datetime, now: dt.datetime) -> str:
    d = (n.date() - now.date()).days
    day = "hoje" if d == 0 else "amanhã" if d == 1 else DAYS[n.weekday()] + f" {n.day:02d}/{n.month:02d}"
    return f"{day} {n:%H:%M}"

class Scheduler(QObject):
    changed = Signal()
    fire = Signal(object)         # Schedule que venceu: quem ouve executa

    def __init__(self):
        super().__init__()
        self.items: list = []
        self._load()
        self._t = QTimer(self, interval=20_000); self._t.timeout.connect(self.tick)
        self._t.start(); QTimer.singleShot(3000, self.tick)

    def _load(self):
        try:
            for d in json.loads(FILE.read_text(encoding="utf-8")):
                self.items.append(Schedule(**d))
        except (OSError, ValueError, TypeError):
            pass

    def save(self):
        try:
            CONF.mkdir(parents=True, exist_ok=True)
            FILE.write_text(json.dumps([asdict(s) for s in self.items], ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError:
            pass

    def add(self, **kw) -> Schedule:
        s = Schedule(id=uuid.uuid4().hex[:10], **kw)
        self.items.append(s); self.save(); self.changed.emit(); return s

    def remove(self, sid: str):
        self.items = [s for s in self.items if s.id != sid]; self.save(); self.changed.emit()

    def set_enabled(self, sid: str, on: bool):
        for s in self.items:
            if s.id == sid:
                s.enabled = on
        self.save(); self.changed.emit()

    def mark_run(self, s: Schedule, note: str = ""):
        s.last_run = time.time(); s.last_note = note
        if s.kind == "once":
            s.enabled = False
        self.save(); self.changed.emit()

    def tick(self):
        now = dt.datetime.now()
        for s in list(self.items):
            if is_due(s, now):
                self.mark_run(s, "iniciado")
                self.fire.emit(s)

    def upcoming(self) -> list:
        now = dt.datetime.now()
        rows = [(next_occurrence(s, now), s) for s in self.items if s.enabled]
        return sorted([(n, s) for n, s in rows if n], key=lambda t: t[0])
