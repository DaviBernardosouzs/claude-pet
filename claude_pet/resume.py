"""«Onde parei?»: resumo local (sem gastar tokens) da ultima conversa de uma pasta: o que voce pediu e como o Claude terminou."""
import re

from . import history

def _clean(s: str, n: int) -> str:
    s = re.sub(r"```.*?```", " ", s or "", flags=re.S); s = re.sub(r"[`*_#>]+", "", s); s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[:n - 1].rstrip() + "…"

def last_context(cwd: str):
    """None se a pasta nao tem conversa; senao {'ago','title','ask','end','turns'}."""
    proj = next((p for p in history.projects() if p.cwd == cwd), None)
    if not proj or not proj.sessions:
        return None
    s = max(proj.sessions, key=lambda x: x.mtime)
    msgs = history.load_messages(s.path, limit=60)
    users = [m for m in msgs if m["role"] == "user"]
    asst = [m for m in msgs if m["role"] == "assistant"]
    if not users:
        return None
    end = ""
    if asst:
        texts = [t for k, t in asst[-1]["parts"] if k == "text" and t.strip()]
        end = texts[-1] if texts else ""
    return {"ago": history.ago(s.mtime), "title": s.title or "", "ask": _clean(users[-1]["text"], 140), "end": _clean(end, 220), "turns": len(users), "id": s.id}
