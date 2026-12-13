"""Faz as conversas do pet aparecerem no historico normal do Claude (`claude --resume`, app desktop).

O Claude Code marca sessoes abertas com `-p` como "sdk-cli" e o seletor de historico as esconde. Trocamos a marca para "cli".
A troca mantem o tamanho do arquivo (espacos depois do valor) e escreve so nesses bytes: se o Claude estiver gravando no mesmo
arquivo ao mesmo tempo, nada se perde.
"""
import glob, os

import re

# formatos conhecidos da marca (JSON compacto e com espaco depois dos dois-pontos); cada troca mantem o tamanho
PAIRS = [(b'"entrypoint":"sdk-cli"', b'"entrypoint":"cli"    '), (b'"entrypoint": "sdk-cli"', b'"entrypoint": "cli"    ')]
ANY = re.compile(rb'"entrypoint"\s*:\s*"sdk-cli"')
broken = False          # vira True se o Claude Code mudar o formato e a troca deixar de funcionar (o historico esconderia as conversas do pet)

def make_visible(session_id: str, root: str = "") -> int:
    """-> quantas marcas foram trocadas (0 se a sessao nao existe ou ja esta visivel)."""
    global broken
    if not session_id or "/" in session_id:
        return 0
    root = root or os.path.expanduser("~/.claude/projects")
    n = 0
    for path in glob.glob(os.path.join(root, "*", session_id + ".jsonl")):
        try:
            with open(path, "r+b") as f:
                data = f.read()
                for old, new in PAIRS:
                    pos = data.find(old)
                    while pos != -1:
                        f.seek(pos); f.write(new); n += 1
                        pos = data.find(old, pos + len(old))
            if n == 0 and ANY.search(data):                       # a marca existe, mas num formato que nao conhecemos
                broken = True
            elif n:
                broken = False
        except OSError:
            pass
    return n

def check_recent(root: str = "") -> str:
    """Para o `doctor`: confere as sessoes mais recentes do pet. -> '' se tudo certo, ou o aviso."""
    root = root or os.path.expanduser("~/.claude/projects")
    files = sorted(glob.glob(os.path.join(root, "*", "*.jsonl")), key=os.path.getmtime, reverse=True)[:30]
    stuck = 0
    for path in files:
        try:
            with open(path, "rb") as f:
                head = f.read(65536)
        except OSError:
            continue
        if ANY.search(head) and not any(old in head for old, _ in PAIRS):
            stuck += 1
    return (f"{stuck} sessão(ões) recente(s) usam um formato de marca que o pet não reconhece: o Claude Code pode ter mudado. "
            "As conversas continuam gravadas (claude --resume <id>), mas podem não aparecer no histórico.") if stuck else ""
