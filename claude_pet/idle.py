"""Quanto tempo faz que voce nao mexe no teclado nem no mouse (segundos), ou None se o sistema nao deixa medir."""
import os, subprocess, sys

def seconds():
    fake = os.environ.get("CLAUDE_PET_FAKE_IDLE")
    if fake not in (None, ""):
        return float(fake)
    try:
        if sys.platform.startswith("win"):
            import ctypes
            from ctypes import wintypes
            class LASTINPUTINFO(ctypes.Structure):
                _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]
            info = LASTINPUTINFO(); info.cbSize = ctypes.sizeof(info)
            if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
                return None
            return max(0.0, (ctypes.windll.kernel32.GetTickCount() - info.dwTime) / 1000.0)
        if sys.platform == "darwin":
            out = subprocess.run(["ioreg", "-c", "IOHIDSystem"], capture_output=True, text=True, timeout=3).stdout
            for line in out.splitlines():
                if "HIDIdleTime" in line:
                    return int(line.split("=")[-1].strip()) / 1e9
            return None
        out = subprocess.run(["qdbus6", "org.freedesktop.ScreenSaver", "/ScreenSaver", "GetSessionIdleTime"], capture_output=True, text=True, timeout=3)
        if out.returncode == 0 and out.stdout.strip().isdigit():
            return int(out.stdout.strip()) / 1000.0
        return logind()                                    # Wayland (KDE): a API acima nao existe; usa a dica de ociosidade do systemd
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return None

def logind():
    """Dica de ociosidade do systemd-logind (o KDE a liga quando a tela escurece/bloqueia: e grossa, mas nao le teclado nem mouse)."""
    import time
    out = subprocess.run(["loginctl", "show-session", os.environ.get("XDG_SESSION_ID", "auto"), "-p", "IdleHint", "-p", "IdleSinceHint"],
                         capture_output=True, text=True, timeout=3)
    kv = dict(line.split("=", 1) for line in out.stdout.splitlines() if "=" in line)
    if out.returncode != 0 or "IdleHint" not in kv:
        return None
    if kv["IdleHint"] != "yes":
        return 0.0
    since = int(kv.get("IdleSinceHint") or 0) / 1e6
    return max(0.0, time.time() - since) if since else 0.0
