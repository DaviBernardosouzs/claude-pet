"""Rascunho da mensagem: se voce fecha o chat no meio de uma mensagem, ela volta na proxima vez (um por pasta de projeto)."""
import json, os, pathlib

PATH = pathlib.Path(os.environ.get("XDG_CONFIG_HOME") or pathlib.Path.home() / ".config") / "claude-pet" / "drafts.json"

def _all() -> dict:
    try:
        return json.loads(PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}

def load(cwd: str) -> str:
    return str(_all().get(cwd, ""))

def save(cwd: str, text: str):
    d = _all()
    if text.strip():
        d[cwd] = text[:20000]
    else:
        d.pop(cwd, None)
    try:
        PATH.parent.mkdir(parents=True, exist_ok=True); PATH.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
