"""Modo demonstracao: esconde o seu nome de usuario e a sua pasta pessoal nos textos da interface (para gravar video ou tirar print)."""
import os, pathlib, re

DEMO = False
_HOME = str(pathlib.Path.home())
_USER = os.environ.get("USER") or os.environ.get("USERNAME") or pathlib.Path.home().name

def set_demo(on: bool):
    global DEMO
    DEMO = bool(on)

def scrub(text: str) -> str:
    if not DEMO or not text:
        return text
    out = text.replace(_HOME, "~")
    if _USER and len(_USER) > 2:
        out = re.sub(rf"\b{re.escape(_USER)}\b", "usuario", out)
    return out
