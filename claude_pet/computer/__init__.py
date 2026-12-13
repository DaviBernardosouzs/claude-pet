"""Controle do computador (mouse, teclado e tela) para o chat do pet, como o «computer use» do Claude no desktop.

Desligado por padrao, sob aprovacao a cada acao e fora do contexto do modelo quando desligado (as ferramentas so sao carregadas se voce ligar).
"""
import os, shutil

def available() -> tuple:
    """(ok, motivo) - o que falta para o controle do computador funcionar nesta maquina."""
    if os.environ.get("CLAUDE_PET_FAKE_INPUT"):
        return True, ""
    if not shutil.which("spectacle"):
        return False, "Falta o Spectacle (captura de tela do KDE)."
    if not os.access("/dev/uinput", os.W_OK):
        return False, "Sem permissão para criar mouse e teclado virtuais (/dev/uinput). Adicione o seu usuário ao grupo «input» ou crie uma regra udev e reinicie a sessão."
    return True, ""
