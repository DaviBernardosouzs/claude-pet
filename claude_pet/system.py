"""Integracao com o sistema: iniciar com o computador e entrada no menu/Launchpad/Menu Iniciar (Linux, macOS e Windows)."""
import os, pathlib, plistlib, shutil, subprocess, sys

from .plat import IS_MAC, IS_WIN

HOME = pathlib.Path.home
def _xdg(var, default):
    return pathlib.Path(os.environ.get(var) or HOME() / default)

def exec_args() -> list:
    """Como relancar o pet, sem janela de console no Windows."""
    from .launch import FROZEN, gui_exe
    if FROZEN:
        return [gui_exe()]
    if IS_WIN:
        gui = shutil.which("claude-pet-gui")
        if gui:
            return [gui]
        pyw = pathlib.Path(sys.executable).with_name("pythonw.exe")
        return [str(pyw if pyw.exists() else sys.executable), "-m", "claude_pet"]
    found = shutil.which("claude-pet")
    return [found] if found else [sys.executable, "-m", "claude_pet"]

def watch_args() -> list:
    return exec_args() + ["watch"]

def autostart_args() -> list:
    """O que o inicio automatico executa: o vigia (abre o pet quando o Claude abrir) ou o proprio pet (junto com o computador)."""
    try:
        from .settings import Settings
        mode = Settings.load().launch_mode
    except Exception:
        mode = "login"
    return watch_args() if mode == "with-claude" else exec_args()

def exec_cmd() -> str:
    return " ".join(f'"{a}"' if " " in a else a for a in exec_args())

def _cmd_of(args: list) -> str:
    return " ".join(f'"{a}"' if " " in a else a for a in args)

ICON_SRC = pathlib.Path(__file__).resolve().parent / "assets" / "logo" / "claude-spark-256.png"

# ---------------- Linux
def autostart_file() -> pathlib.Path:
    if IS_MAC: return HOME() / "Library" / "LaunchAgents" / "com.claude-pet.plist"
    if IS_WIN: return _win_startup() / "Claude Pet.lnk"
    return _xdg("XDG_CONFIG_HOME", ".config") / "autostart" / "claude-pet.desktop"

def menu_file() -> pathlib.Path:
    if IS_MAC: return HOME() / "Applications" / "Claude Pet.app"
    if IS_WIN: return _win_programs() / "Claude Pet.lnk"
    return _xdg("XDG_DATA_HOME", ".local/share") / "applications" / "claude-pet.desktop"

def icon_file() -> pathlib.Path:
    return _xdg("XDG_DATA_HOME", ".local/share") / "icons" / "hicolor" / "256x256" / "apps" / "claude-pet.png"

def _desktop(extra: str = "", args: list = None) -> str:
    return ("[Desktop Entry]\nType=Application\nName=Claude Pet\nComment=Mascote que acompanha o seu Claude Code\n"
            f"Exec={_cmd_of(args) if args else exec_cmd()}\nIcon=claude-pet\nTerminal=false\nCategories=Utility;Development;\nStartupNotify=false\n{extra}")

# ---------------- macOS
def launch_agent_plist() -> bytes:
    return plistlib.dumps({"Label": "com.claude-pet", "ProgramArguments": autostart_args(), "RunAtLoad": True, "KeepAlive": False,
                           "ProcessType": "Interactive", "LimitLoadToSessionType": "Aqua"})

def app_bundle_files() -> dict:
    """Um .app minimo (aparece no Launchpad/Spotlight): so chama o pet. Sem Dock (LSUIElement)."""
    info = plistlib.dumps({"CFBundleName": "Claude Pet", "CFBundleDisplayName": "Claude Pet", "CFBundleIdentifier": "com.claude-pet.app",
                           "CFBundleExecutable": "claude-pet", "CFBundlePackageType": "APPL", "CFBundleVersion": "1", "LSUIElement": True})
    cmd = " ".join(f"'{a}'" for a in exec_args())
    return {"Contents/Info.plist": info, "Contents/MacOS/claude-pet": f"#!/bin/bash\nexec {cmd}\n".encode()}

# ---------------- Windows
def _win_startup() -> pathlib.Path:
    return pathlib.Path(os.environ.get("APPDATA", HOME() / "AppData" / "Roaming")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"

def _win_programs() -> pathlib.Path:
    return pathlib.Path(os.environ.get("APPDATA", HOME() / "AppData" / "Roaming")) / "Microsoft" / "Windows" / "Start Menu" / "Programs"

def shortcut_script(lnk: pathlib.Path, args: list = None) -> str:
    """PowerShell que cria o atalho (nao existe API de atalho na biblioteca padrao do Python)."""
    a = args or exec_args(); q = lambda t: t.replace("'", "''")
    args = " ".join(f'"{x}"' for x in a[1:])
    return (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{q(str(lnk))}');$s.TargetPath='{q(a[0])}';$s.Arguments='{q(args)}';"
            f"$s.WindowStyle=7;$s.Description='Mascote que acompanha o seu Claude Code';$s.Save()")

def _make_shortcut(lnk: pathlib.Path, args: list = None):
    lnk.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", shortcut_script(lnk, args)], capture_output=True, timeout=30, check=False)

# ---------------- API
def autostart_enabled() -> bool:
    return autostart_file().exists()

def set_autostart(on: bool):
    f = autostart_file()
    if on:
        if IS_MAC:
            f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(launch_agent_plist())
        elif IS_WIN:
            _make_shortcut(f, autostart_args())
        else:
            f.parent.mkdir(parents=True, exist_ok=True); f.write_text(_desktop("X-GNOME-Autostart-enabled=true\nX-KDE-autostart-after=panel\n", autostart_args()), encoding="utf-8")
    elif f.exists():
        f.unlink()

def watcher_pid() -> int:
    try:
        return int(open(os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "claude-pet", "watch.pid")).read().strip())
    except (OSError, ValueError):
        return 0

def apply_launch_mode(mode: str):
    """Troca entre 'abrir so quando o Claude abrir' (vigia) e 'abrir junto com o computador': reescreve o inicio automatico e liga ou desliga o vigia agora."""
    import signal
    if autostart_enabled():
        set_autostart(True)
    pid = watcher_pid()
    if mode == "with-claude":
        if not pid or not _pid_alive(pid):
            subprocess.Popen(watch_args(), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             **({"creationflags": 0x00000008 | 0x08000000} if IS_WIN else {"start_new_session": True}))
    elif pid and _pid_alive(pid) and hasattr(signal, "SIGTERM") and pid != os.getpid():
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass

def stop_watcher():
    """Encerra o vigia (usado ao desinstalar, para ele nao reabrir o pet)."""
    import signal
    pid = watcher_pid()
    if pid and pid != os.getpid() and _pid_alive(pid):
        try:
            if IS_WIN:
                subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, timeout=10)
            else:
                os.kill(pid, signal.SIGTERM)
        except (OSError, subprocess.SubprocessError):
            pass

def _pid_alive(pid: int) -> bool:
    from .watch import _alive
    return _alive(pid)

def install_menu_entry():
    if IS_MAC:
        app = menu_file()
        for rel, data in app_bundle_files().items():
            f = app / rel; f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(data)
        (app / "Contents" / "MacOS" / "claude-pet").chmod(0o755)
        return
    if IS_WIN:
        _make_shortcut(menu_file()); return
    if ICON_SRC.exists():
        icon_file().parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(ICON_SRC, icon_file())
    menu_file().parent.mkdir(parents=True, exist_ok=True); menu_file().write_text(_desktop(), encoding="utf-8")

def remove_menu_entry():
    m = menu_file()
    if m.is_dir():
        shutil.rmtree(m, ignore_errors=True)
    elif m.exists():
        m.unlink()
    if not (IS_MAC or IS_WIN) and icon_file().exists():
        icon_file().unlink()
