"""Diferencas entre Linux, macOS e Windows num lugar so."""
import os, sys, tempfile

IS_WIN = sys.platform.startswith("win")
IS_MAC = sys.platform == "darwin"
IS_LINUX = not IS_WIN and not IS_MAC

def name() -> str:
    return "Windows" if IS_WIN else "macOS" if IS_MAC else "Linux"

def sock_path() -> str:
    """Endereco local do pet. Linux/macOS: socket unix. Windows: pipe nomeado (o Qt monta \\\\.\\pipe\\<nome>)."""
    if IS_WIN:
        return "claude-pet"
    base = os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()
    suffix = "" if os.environ.get("XDG_RUNTIME_DIR") else f"-{os.getuid()}"            # /tmp e compartilhado: um socket por usuario
    return os.path.join(base, f"claude-pet{suffix}.sock")
