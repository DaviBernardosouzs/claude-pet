"""Numeros de produtividade a partir do que o pet ja guarda (tarefas dos agentes e conversas do Claude). Nada e estimado nem inventado."""
import datetime as dt
from dataclasses import dataclass

DAYS_PT = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]

@dataclass
class Day:
    date: dt.date
    tasks: int = 0          # agentes concluidos
    seconds: float = 0.0    # tempo dos agentes trabalhando
    cost: float = 0.0       # US$ dos agentes
    files: int = 0          # arquivos que os agentes mudaram
    approved: int = 0       # resultados commitados ou mesclados
    chats: int = 0          # conversas do Claude mexidas no dia

    @property
    def label(self) -> str:
        return DAYS_PT[self.date.weekday()]

def week(tasks: list, sessions: list, days: int = 7, today: dt.date = None) -> list:
    """-> [Day] dos ultimos `days` dias (o mais antigo primeiro). tasks = Task; sessions = timestamps (mtime) de conversas."""
    today = today or dt.date.today()
    rows = {today - dt.timedelta(days=i): Day(today - dt.timedelta(days=i)) for i in range(days)}
    for t in tasks:
        if t.status == "done" and t.finished:
            d = rows.get(dt.date.fromtimestamp(t.finished))
            if d:
                d.tasks += 1; d.seconds += t.elapsed; d.cost += t.cost; d.files += len(t.changes); d.approved += 1 if (t.committed or t.merged) else 0
    for ts in sessions:
        d = rows.get(dt.date.fromtimestamp(ts))
        if d:
            d.chats += 1
    return [rows[k] for k in sorted(rows)]

def total(days: list) -> Day:
    t = Day(days[-1].date if days else dt.date.today())
    for d in days:
        t.tasks += d.tasks; t.seconds += d.seconds; t.cost += d.cost; t.files += d.files; t.approved += d.approved; t.chats += d.chats
    return t

def hm(sec: float) -> str:
    m = int(sec // 60)
    return f"{m // 60}h{m % 60:02d}" if m >= 60 else f"{m} min"
