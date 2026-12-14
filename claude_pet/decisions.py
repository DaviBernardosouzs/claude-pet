"""Memoria de decisoes por projeto: o que ficou combinado ('usamos Postgres', 'nada de classes') entra no prompt de toda conversa dali."""
import datetime as dt, json, os, pathlib

from . import profiles

MAX_ITEMS, MAX_CHARS = 25, 1400

def _file() -> pathlib.Path:
    return pathlib.Path(os.environ.get("XDG_CONFIG_HOME") or pathlib.Path.home() / ".config") / "claude-pet" / "decisions.json"

def _load() -> dict:
    try:
        d = json.loads(_file().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}

def _save(d: dict):
    f = _file()
    try:
        f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except OSError:
        pass

def key_for(cwd: str) -> str:
    """Pasta-mae mais proxima que ja tem decisoes; senao a propria pasta (assim subpastas herdam do projeto)."""
    cwd = profiles._norm(cwd); best = ""
    for k in _load():
        nk = profiles._norm(k)
        if cwd == nk or cwd.startswith(nk.rstrip(os.sep) + os.sep):
            if len(nk) > len(best):
                best = nk
    return best or cwd

def items(cwd: str) -> list:
    return _load().get(key_for(cwd), [])

def add(cwd: str, text: str) -> bool:
    text = " ".join((text or "").split())[:400]
    if len(text) < 3:
        return False
    d = _load(); k = key_for(cwd); lst = [x for x in d.get(k, []) if x["text"].lower() != text.lower()]
    lst.append({"text": text, "date": dt.date.today().isoformat()}); d[k] = lst[-MAX_ITEMS:]; _save(d); return True

def remove(cwd: str, index: int):
    d = _load(); k = key_for(cwd); lst = d.get(k, [])
    if 0 <= index < len(lst):
        lst.pop(index); d[k] = lst
        if not lst: d.pop(k, None)
        _save(d)

def block(cwd: str) -> str:
    """Texto para somar ao prompt de sistema; '' se nao ha decisoes. Mais recentes primeiro, cortado em ~1400 caracteres."""
    lst = items(cwd)
    if not lst:
        return ""
    out = "Decisões já tomadas neste projeto (respeite-as e não as reabra sem motivo):"
    for x in reversed(lst):
        line = f"\n- {x['text']} ({x['date']})"
        if len(out) + len(line) > MAX_CHARS:
            break
        out += line
    return out
