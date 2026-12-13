"""Abre um comando num terminal, qualquer que seja o do sistema (Linux, macOS ou Windows)."""
import ntpath, os, shlex, shutil, subprocess

from .plat import IS_MAC, IS_WIN

# (executavel, argumentos antes do comando) - Linux
TERMINALS = [("konsole", ["-e"]), ("gnome-terminal", ["--"]), ("xfce4-terminal", ["-x"]), ("kitty", []), ("alacritty", ["-e"]),
             ("wezterm", ["start", "--"]), ("tilix", ["-e"]), ("xterm", ["-e"]), ("x-terminal-emulator", ["-e"])]

def find_terminal():
    if IS_MAC:
        return ("/usr/bin/osascript", []) if shutil.which("osascript") else None
    if IS_WIN:
        wt = shutil.which("wt")
        return (wt, []) if wt else (shutil.which("cmd") or "cmd.exe", [])
    pref = os.environ.get("TERMINAL", "")
    cands = ([(pref, ["-e"])] if pref else []) + TERMINALS
    for name, args in cands:
        path = shutil.which(name)
        if path:
            return path, args
    return None

def mac_script(cmd: list, cwd: str = "") -> list:
    """Argumentos do osascript que abrem o Terminal.app rodando o comando."""
    line = (f"cd {shlex.quote(cwd)} && " if cwd else "") + " ".join(shlex.quote(c) for c in cmd)
    esc = line.replace("\\", "\\\\").replace('"', '\\"')
    return ["-e", 'tell application "Terminal"', "-e", "activate", "-e", f'do script "{esc}"', "-e", "end tell"]

def windows_command(path: str, cmd: list, cwd: str = "") -> list:
    """Windows Terminal (wt) se existir; senao uma janela nova do cmd que continua aberta (/k)."""
    if ntpath.basename(path).lower().startswith("wt"):
        return [path] + (["-d", cwd] if cwd else []) + cmd
    return [path, "/c", "start", "", "cmd", "/k"] + cmd

def open_in_terminal(cmd: list, cwd: str = "") -> bool:
    t = find_terminal()
    if not t:
        return False
    path, args = t
    try:
        if IS_MAC:
            subprocess.Popen([path] + mac_script(cmd, cwd))
        elif IS_WIN:
            subprocess.Popen(windows_command(path, cmd, cwd), cwd=cwd or None)
        else:
            full = [path] + (["--workdir", cwd] if cwd and os.path.basename(path) == "konsole" else []) + args + cmd
            subprocess.Popen(full, cwd=cwd or None, start_new_session=True)
        return True
    except OSError:
        return False
