"""Nomes de teclas comuns aos tres sistemas ('ctrl+shift+t', 'Return', 'cmd+c'). Cada sistema traduz os nomes para os seus codigos."""
from .uinput import KEYS

NAMES = set(KEYS)
ALIASES = {"control": "ctrl", "ctl": "ctrl", "return": "enter", "escape": "esc", "del": "delete", "pgup": "pageup", "pgdn": "pagedown", "pgdown": "pagedown",
           "windows": "super", "win": "super", "meta": "super", "cmd": "super", "option": "alt", "spacebar": "space", "bksp": "backspace", "ins": "insert",
           "-": "minus", "=": "equal", "[": "lbracket", "]": "rbracket", ";": "semicolon", "'": "apostrophe", "`": "grave", "\\": "backslash", ",": "comma", ".": "period", "/": "slash"}

def normalize(combo: str) -> list:
    """'ctrl+shift+t' -> ['ctrl', 'shift', 't'] (modificadoras primeiro). Levanta ValueError se alguma tecla for desconhecida."""
    names = []
    for part in [p.strip().lower() for p in combo.replace(" ", "").split("+") if p.strip()]:
        name = ALIASES.get(part, part)
        if name not in NAMES:
            raise ValueError(f"tecla desconhecida: {part!r}")
        names.append(name)
    if not names:
        raise ValueError("combinacao vazia")
    mods = ("ctrl", "shift", "alt", "super")
    return [n for n in names if n in mods] + [n for n in names if n not in mods]

