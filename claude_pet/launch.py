"""Como relancar o proprio pet: pelo Python (instalacao em venv) ou pelo executavel (pacote autonomo, sem Python instalado)."""
import os, sys

FROZEN = bool(getattr(sys, "frozen", False))        # True dentro do pacote feito com PyInstaller

def _sibling(name: str) -> str:
    return os.path.join(os.path.dirname(sys.executable), name + (".exe" if os.name == "nt" else ""))

def gui_exe() -> str:
    """Executavel que abre o pet (no Windows, a versao sem janela de console)."""
    return _sibling("claude-pet-gui" if os.name == "nt" else "claude-pet")

def cli_exe() -> str:
    return _sibling("claude-pet")

def hook_exe() -> str:
    return _sibling("claude-pet-hook")

def pet_cmd(*args: str) -> list:
    """Linha de comando para rodar o pet (ou um subcomando dele) como um processo novo."""
    if FROZEN:
        return [gui_exe(), *args]
    return [sys.executable, "-m", "claude_pet", *args]

def module_cmd(module: str) -> tuple:
    """(comando, argumentos) de um modulo que roda como servidor, como o do controle do PC."""
    if FROZEN:
        return cli_exe(), ["computer-server"]
    return sys.executable, ["-m", module]
