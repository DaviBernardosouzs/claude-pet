"""Escolhe o mouse e teclado virtuais do sistema (Linux: uinput, macOS: CoreGraphics, Windows: SendInput)."""
import os, sys

def Virtual():
    if os.environ.get("CLAUDE_PET_FAKE_INPUT") or sys.platform.startswith("linux"):
        from .uinput import Virtual as V
    elif sys.platform == "darwin":
        from .quartz import Virtual as V
    else:
        from .winput import Virtual as V
    return V()

def parse_combo(combo: str) -> list:
    from .keys import normalize
    normalize(combo)                       # valida os nomes (levanta ValueError)
    return [combo]
