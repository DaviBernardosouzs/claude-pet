"""Reconhece quando o que voce copiou parece um erro ou stack trace (so se voce ligar o aviso; o texto nunca sai do computador nem e enviado sem voce pedir)."""
import re

PATTERNS = [
    re.compile(r"Traceback \(most recent call last\)"),
    re.compile(r"^\s+at .+\(.+:\d+(:\d+)?\)\s*$", re.M),                       # stack do JS/Java
    re.compile(r"\b[A-Za-z_.]*(Error|Exception)\b: .+"),
    re.compile(r"npm ERR!|error\[E\d+\]|panic:|segmentation fault|command not found|Permission denied|ModuleNotFoundError|fatal: |FAILED|Cannot find module|undefined reference"),
    re.compile(r"^\s*File \".+\", line \d+", re.M),
]

def looks_like_error(text: str) -> bool:
    t = (text or "").strip()
    if len(t) < 30 or len(t) > 20000 or re.fullmatch(r"https?://\S+", t):
        return False
    return any(p.search(t) for p in PATTERNS)
