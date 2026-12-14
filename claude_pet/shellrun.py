"""Terminal rapido do chat: `!comando` roda no shell, na pasta do projeto, e mostra a saida para voce perguntar ao Claude sobre ela."""
import sys

MAX_OUT = 20000
TIMEOUT_MS = 120_000

def shell_args(cmd: str) -> tuple:
    if sys.platform.startswith("win"):
        return "cmd", ["/c", cmd]
    return "/bin/sh", ["-c", cmd]

def clip(out: str) -> str:
    out = out.rstrip()
    if len(out) <= MAX_OUT:
        return out
    return out[:MAX_OUT // 2] + f"\n… ({len(out) - MAX_OUT} caracteres cortados) …\n" + out[-MAX_OUT // 2:]

def block(cmd: str, out: str, code: int, timed_out: bool = False) -> str:
    """Markdown mostrado no chat: o comando e a saida."""
    tail = "\n(parou: passou de 2 minutos)" if timed_out else ("" if code == 0 else f"\n(saiu com código {code})")
    return f"```\n$ {cmd}\n{clip(out) or '(sem saída)'}{tail}\n```"
