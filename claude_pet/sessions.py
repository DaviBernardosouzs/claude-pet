"""Faz as conversas do pet aparecerem no historico normal do Claude (`claude --resume`, app desktop).

O Claude Code marca sessoes abertas com `-p` como "sdk-cli" e o seletor de historico as esconde. Trocamos a marca para "cli".
A troca mantem o tamanho do arquivo (espacos depois do valor) e escreve so nesses bytes: se o Claude estiver gravando no mesmo
arquivo ao mesmo tempo, nada se perde.
"""
import glob, os

OLD = b'"entrypoint":"sdk-cli"'
NEW = b'"entrypoint":"cli"    '                        # mesmo tamanho; continua JSON valido
assert len(OLD) == len(NEW)

def make_visible(session_id: str, root: str = "") -> int:
    """-> quantas marcas foram trocadas (0 se a sessao nao existe ou ja esta visivel)."""
    if not session_id or "/" in session_id:
        return 0
    root = root or os.path.expanduser("~/.claude/projects")
    n = 0
    for path in glob.glob(os.path.join(root, "*", session_id + ".jsonl")):
        try:
            with open(path, "r+b") as f:
                data = f.read()
                pos = data.find(OLD)
                while pos != -1:
                    f.seek(pos); f.write(NEW); n += 1
                    pos = data.find(OLD, pos + len(OLD))
        except OSError:
            pass
    return n
