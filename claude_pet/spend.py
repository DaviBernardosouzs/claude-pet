"""Gasto do dia (US$) e o alerta quando passa do limite escolhido. Fica so no computador (~/.config/claude-pet/spend.json)."""
import datetime, json, os, pathlib

PATH = pathlib.Path(os.environ.get("XDG_CONFIG_HOME") or pathlib.Path.home() / ".config") / "claude-pet" / "spend.json"

def _today() -> str:
    return datetime.date.today().isoformat()

def load() -> dict:
    try:
        d = json.loads(PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    if d.get("date") != _today():
        d = {"date": _today(), "chat": 0.0, "alerted": False}
    return d

def save(d: dict):
    try:
        PATH.parent.mkdir(parents=True, exist_ok=True); PATH.write_text(json.dumps(d), encoding="utf-8")
    except OSError:
        pass

class Tracker:
    """Soma o custo da conversa do chat (que reinicia a cada chat novo) e o dos agentes, no dia."""
    def __init__(self):
        self.last = 0.0

    def poll(self, chat_total: float, agents_today: float, limit: float):
        """Devolve (gasto_do_dia, deve_avisar). Avisa uma vez por dia, ao passar do limite (limit 0 = desligado)."""
        d = load()
        delta = chat_total - self.last
        self.last = chat_total
        if delta > 0:
            d["chat"] = float(d.get("chat", 0.0)) + delta
        total = d["chat"] + agents_today
        warn = bool(limit) and total >= limit and not d.get("alerted")
        if warn:
            d["alerted"] = True
        save(d)
        return total, warn
