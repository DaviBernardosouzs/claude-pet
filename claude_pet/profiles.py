"""Perfis de projeto: cada pasta pode ter o seu modelo, modo de aprovacao, Chrome, MCPs desligados e um prompt inicial.

O que o perfil nao define, herda do geral. Mudar um chip no chat grava no perfil se ele ja define aquela chave; senao, no geral.
"""
import json, os, pathlib

CONF = pathlib.Path(os.environ.get("XDG_CONFIG_HOME") or pathlib.Path.home() / ".config") / "claude-pet"
KEYS = ("model", "perm_mode", "chrome", "mcp_off", "prompt")

def _file() -> pathlib.Path:
    return pathlib.Path(os.environ.get("XDG_CONFIG_HOME") or pathlib.Path.home() / ".config") / "claude-pet" / "profiles.json"

def load() -> dict:
    try:
        d = json.loads(_file().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}

def save(d: dict):
    f = _file()
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except OSError:
        pass

def _norm(p: str) -> str:
    return os.path.normpath(os.path.expanduser(p or ""))

def find_key(cwd: str) -> str:
    """Chave do perfil que vale para essa pasta: ela mesma ou a pasta-mae mais proxima que tenha perfil ('' se nao ha)."""
    cwd = _norm(cwd); best = ""
    for k in load():
        nk = _norm(k)
        if cwd == nk or cwd.startswith(nk.rstrip(os.sep) + os.sep):
            if len(nk) > len(_norm(best)):
                best = k
    return best

def get(cwd: str) -> dict:
    k = find_key(cwd)
    return {a: b for a, b in load().get(k, {}).items() if a in KEYS} if k else {}

def get_pref(settings, cwd: str, key: str):
    prof = get(cwd)
    return prof[key] if key in prof else getattr(settings, key, "" if key == "prompt" else None)

def set_pref(settings, cwd: str, key: str, value) -> bool:
    """Grava no perfil se ele ja define essa chave; senao no geral (settings). -> True se foi no perfil."""
    k = find_key(cwd)
    if k and key in load().get(k, {}):
        d = load(); d[k][key] = value; save(d); return True
    setattr(settings, key, value); settings.save(); return False

def put(cwd: str, values: dict):
    """Cria ou substitui o perfil dessa pasta so com as chaves definidas (as demais herdam do geral)."""
    d = load(); vals = {k: v for k, v in values.items() if k in KEYS and v is not None}
    if vals:
        d[_norm(cwd)] = vals
    else:
        d.pop(_norm(cwd), None)
    save(d)

def remove(cwd: str):
    d = load(); d.pop(find_key(cwd) or _norm(cwd), None); save(d)

def prompt_of(cwd: str) -> str:
    return str(get(cwd).get("prompt") or "").strip()
