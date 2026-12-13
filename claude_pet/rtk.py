"""RTK (rtk-ai/rtk): filtra a saida dos comandos antes de chegar ao Claude. O pet so detecta, mostra a economia e abre a instalacao
num terminal depois de voce confirmar: nunca baixa nem instala nada sozinho."""
import json, pathlib, shutil, subprocess

from .plat import IS_LINUX, IS_MAC, IS_WIN

SETTINGS = pathlib.Path.home() / ".claude" / "settings.json"
SCRIPT = "curl -fsSL https://raw.githubusercontent.com/rtk-ai/rtk/refs/heads/master/install.sh | sh"

def installed() -> bool:
    return shutil.which("rtk") is not None

def hook_on() -> bool:
    """O `rtk init -g` registra um hook do RTK no settings.json do Claude Code."""
    try:
        d = json.loads(SETTINGS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return "rtk" in json.dumps(d.get("hooks", {})).lower()

def state() -> str:
    """'ativo' (instalado e com hook) | 'sem-hook' (instalado, falta `rtk init -g`) | 'ausente'"""
    if not installed():
        return "ausente"
    return "ativo" if hook_on() else "sem-hook"

def install_steps() -> list:
    """Comandos mostrados na confirmacao, do instalador mais seguro disponivel (gerenciador de pacotes) para o script."""
    if IS_WIN:
        steps = ["winget install rtk-ai.rtk"] if shutil.which("winget") else []
    elif shutil.which("brew"):
        steps = ["brew install rtk"]
    else:
        steps = [SCRIPT]
    return steps + ["rtk init -g"]

def init_step() -> list:
    return ["rtk init -g"]

def terminal_command(steps: list) -> list:
    """Argv para abrir num terminal: roda os passos em sequencia e deixa a janela aberta para voce ler o resultado."""
    if IS_WIN:
        return ["cmd", "/c", " && ".join(steps) + " & pause"]
    joined = " && ".join(steps)
    return ["bash", "-lc", joined + '; echo; echo "Pronto. Pode fechar esta janela."; read -r -p "Enter para fechar " _']

def gain() -> str:
    """Resumo de economia do `rtk gain` (so leitura, sem tokens)."""
    exe = shutil.which("rtk")
    if not exe:
        return ""
    try:
        r = subprocess.run([exe, "gain"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15)
    except (OSError, subprocess.SubprocessError):
        return ""
    return "\n".join((r.stdout or r.stderr).strip().splitlines()[:8])
