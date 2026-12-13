"""Abre um comando num terminal, qualquer que seja o do sistema (nao so o Konsole)."""
import os, shutil, subprocess

# (executavel, argumentos antes do comando)
TERMINALS = [("konsole", ["-e"]), ("gnome-terminal", ["--"]), ("xfce4-terminal", ["-x"]), ("kitty", []), ("alacritty", ["-e"]),
             ("wezterm", ["start", "--"]), ("tilix", ["-e"]), ("xterm", ["-e"]), ("x-terminal-emulator", ["-e"])]

def find_terminal():
    pref = os.environ.get("TERMINAL", "")
    cands = ([(pref, ["-e"])] if pref else []) + TERMINALS
    for name, args in cands:
        path = shutil.which(name)
        if path:
            return path, args
    return None

def open_in_terminal(cmd: list, cwd: str = "") -> bool:
    t = find_terminal()
    if not t:
        return False
    path, args = t
    full = [path] + (["--workdir", cwd] if cwd and os.path.basename(path) == "konsole" else []) + args + cmd
    try:
        subprocess.Popen(full, cwd=cwd or None, start_new_session=True)
        return True
    except OSError:
        return False
