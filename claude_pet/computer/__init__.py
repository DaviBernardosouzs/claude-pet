"""Controle do computador (mouse, teclado e tela) para o chat do pet, como o «computer use» do Claude no desktop.

Desligado por padrao, sob aprovacao a cada acao e fora do contexto do modelo quando desligado (as ferramentas so sao carregadas se voce ligar).
"""
import os, shutil, sys

def _mac_ok() -> tuple:
    """macOS: precisa da permissao de Acessibilidade (mouse e teclado) e de Gravacao de Tela (print) para o app que roda o pet."""
    try:
        import ctypes, ctypes.util
        lib = ctypes.CDLL(ctypes.util.find_library("ApplicationServices"))
        lib.AXIsProcessTrusted.restype = ctypes.c_bool
        if not lib.AXIsProcessTrusted():
            return False, "Falta a permissão de Acessibilidade: Ajustes do Sistema > Privacidade e Segurança > Acessibilidade, e ative o Terminal (ou o app que abre o pet)."
    except (OSError, AttributeError):
        return False, "Não consegui verificar a permissão de Acessibilidade do macOS."
    return True, ""

def available() -> tuple:
    """(ok, motivo) - o que falta para o controle do computador funcionar nesta maquina."""
    if os.environ.get("CLAUDE_PET_FAKE_INPUT"):
        return True, ""
    if sys.platform == "darwin":
        return _mac_ok()
    if sys.platform.startswith("win"):
        return True, ""
    if not shutil.which("spectacle"):
        return False, "Falta o Spectacle (captura de tela do KDE)."
    if not os.access("/dev/uinput", os.W_OK):
        return False, "Sem permissão para criar mouse e teclado virtuais (/dev/uinput). Adicione o seu usuário ao grupo «input» ou crie uma regra udev e reinicie a sessão."
    return True, ""
