"""Integracao com o sistema: iniciar com o computador e entrada no menu de aplicativos (Linux)."""
import os, pathlib, shutil, sys

HOME = pathlib.Path.home
def _xdg(var, default):
    return pathlib.Path(os.environ.get(var) or HOME() / default)

def autostart_file() -> pathlib.Path: return _xdg("XDG_CONFIG_HOME", ".config") / "autostart" / "claude-pet.desktop"
def menu_file() -> pathlib.Path: return _xdg("XDG_DATA_HOME", ".local/share") / "applications" / "claude-pet.desktop"
def icon_file() -> pathlib.Path: return _xdg("XDG_DATA_HOME", ".local/share") / "icons" / "hicolor" / "256x256" / "apps" / "claude-pet.png"

def exec_cmd() -> str:
    """Como relancar o pet: o comando `claude-pet` se estiver no PATH; senao o mesmo Python com -m."""
    found = shutil.which("claude-pet")
    return found if found else f"{sys.executable} -m claude_pet"

def _desktop(extra: str = "") -> str:
    return ("[Desktop Entry]\nType=Application\nName=Claude Pet\nComment=Mascote que acompanha o seu Claude Code\n"
            f"Exec={exec_cmd()}\nIcon=claude-pet\nTerminal=false\nCategories=Utility;Development;\nStartupNotify=false\n{extra}")

def autostart_enabled() -> bool:
    return autostart_file().exists()

def set_autostart(on: bool):
    f = autostart_file()
    if on:
        f.parent.mkdir(parents=True, exist_ok=True); f.write_text(_desktop("X-GNOME-Autostart-enabled=true\nX-KDE-autostart-after=panel\n"))
    elif f.exists():
        f.unlink()

def install_menu_entry():
    src = pathlib.Path(__file__).resolve().parent / "assets" / "logo" / "claude-spark-256.png"
    if src.exists():
        icon_file().parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(src, icon_file())
    menu_file().parent.mkdir(parents=True, exist_ok=True); menu_file().write_text(_desktop())

def remove_menu_entry():
    for f in (menu_file(), icon_file()):
        if f.exists():
            f.unlink()
