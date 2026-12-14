"""Vigia leve (so biblioteca padrao, sem Qt): abre o pet quando o Claude Code ou o Claude Desktop abrem.

Dispara so na passagem de 'fechado' para 'aberto': se voce fechar o pet com o Claude ainda aberto, ele nao volta sozinho.
"""
import json, os, re, subprocess, sys, time

PET_ENV = "CLAUDE_PET_BY_WATCHER"
NON_INTERACTIVE = re.compile(r"(^|\s)(-p|--print|--bg|--background)(\s|$)|stream-json|\s(agents|logs|stop|rm|attach|auth|plugin|mcp|--version|-v)(\s|$)")
DESKTOP_PATHS = ("claude.app/contents/macos/claude", "anthropicclaude", "windowsapps\\claude_", "windowsapps/claude_", "programs\\claude\\", "programs/claude/", "claude-desktop", "claude desktop")

def classify(procs: list) -> dict:
    """procs = [{'name': str, 'args': str}] -> {'code': bool, 'desktop': bool}. Claude Code so conta se for uma sessao interativa (nao `claude -p`, agentes ou comandos)."""
    code = desktop = False
    for p in procs:
        name, args = (p.get("name") or "").lower(), (p.get("args") or "").lower()
        hay = (args.split(" --", 1)[0] if args else name)
        if any(k in hay for k in DESKTOP_PATHS) or any(k in name for k in ("claude-desktop",)):
            desktop = True; continue
        base = re.split(r"[\\/]", (args.split(" ", 1)[0] if args else name))[-1] if (args or name) else ""
        is_cli = base in ("claude", "claude.exe") or "@anthropic-ai/claude-code" in args or "claude-code/cli" in args
        if is_cli and not NON_INTERACTIVE.search(" " + args + " ") and os.environ.get("CLAUDE_PET_CHILD") is None:
            code = True
    return {"code": code, "desktop": desktop}

def snapshot() -> list:
    """Processos do usuario: [{'name','args'}]. Em Linux le /proc; no macOS usa ps; no Windows, o PowerShell."""
    out = []
    try:
        if sys.platform.startswith("linux"):
            for d in os.listdir("/proc"):
                if not d.isdigit():
                    continue
                try:
                    with open(f"/proc/{d}/cmdline", "rb") as f:
                        args = f.read().replace(b"\0", b" ").decode("utf-8", "replace").strip()
                    if not args or "claude" not in args.lower():
                        continue
                    with open(f"/proc/{d}/environ", "rb") as f:
                        if b"CLAUDE_PET_CHILD=" in f.read():
                            continue                                   # filho do proprio pet (chat, agentes, chamadas de apoio)
                    out.append({"name": os.path.basename(args.split(" ", 1)[0]), "args": args})
                except OSError:
                    continue
        elif sys.platform == "darwin":
            for line in subprocess.run(["ps", "-axo", "args="], capture_output=True, text=True, timeout=5).stdout.splitlines():
                if "claude" in line.lower():
                    out.append({"name": os.path.basename(line.split(" ", 1)[0]), "args": line.strip()})
        else:
            ps = ("Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'claude*' -or $_.CommandLine -like '*claude-code*' } | "
                  "Select-Object Name,ExecutablePath,CommandLine | ConvertTo-Json -Compress")
            raw = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True, text=True, timeout=15).stdout.strip()
            rows = json.loads(raw) if raw else []
            for r in (rows if isinstance(rows, list) else [rows]):
                out.append({"name": r.get("Name") or "", "args": (r.get("CommandLine") or r.get("ExecutablePath") or "")})
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    return out

def pet_running() -> bool:
    try:
        from .hook import connect
        connect(0.3).close(); return True
    except Exception:
        return False

def launch_pet():
    """Abre o pet separado do vigia (nao morre se o vigia fechar)."""
    from .hook import launched_recently, mark_launched
    if launched_recently():
        return                                               # o hook do Claude Code acabou de abrir
    mark_launched()
    env = dict(os.environ); env[PET_ENV] = "1"
    from .launch import FROZEN, pet_cmd
    cmd = pet_cmd()
    if FROZEN:
        subprocess.Popen(cmd, env=env, **({"creationflags": 0x00000008 | 0x08000000} if sys.platform.startswith("win") else {"start_new_session": True}),
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return
    if sys.platform.startswith("win"):
        pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        cmd[0] = pyw if os.path.exists(pyw) else sys.executable
        subprocess.Popen(cmd, env=env, creationflags=0x00000008 | 0x08000000, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        subprocess.Popen(cmd, env=env, start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def step(prev: dict, snap=None, running=None, launch=None, want=None) -> dict:
    """Um passo do vigia (injetavel para teste). Abre o pet quando algo do Claude passa de fechado para aberto e o pet nao esta rodando."""
    snap = snap or snapshot; running = running or pet_running; launch = launch or launch_pet
    now = classify(snap()); want = want or {"code": True, "desktop": True}
    opened = [k for k in ("code", "desktop") if now[k] and not prev.get(k) and want.get(k)]
    if opened and not running():
        launch()
    return now

def settings() -> dict:
    p = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "claude-pet", "settings.json")
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}

def lock() -> bool:
    """Um vigia por usuario. -> False se ja existe outro vivo."""
    base = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"); path = os.path.join(base, "claude-pet", "watch.pid")
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        try:
            old = int(open(path).read().strip())
            if old != os.getpid() and _alive(old):
                return False
        except (OSError, ValueError):
            pass
        with open(path, "w") as f:
            f.write(str(os.getpid()))
    except OSError:
        pass
    return True

def _alive(pid: int) -> bool:
    try:
        if sys.platform.startswith("win"):
            out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}"], capture_output=True, text=True, timeout=5).stdout
            return str(pid) in out
        os.kill(pid, 0); return True
    except PermissionError:
        return True                                       # existe, e de outro usuario
    except (OSError, subprocess.SubprocessError):
        return False

def run(interval: float = 4.0):
    if not lock():
        return
    prev = classify(snapshot())                       # o que ja estava aberto quando o vigia comecou nao dispara
    while True:
        time.sleep(interval)
        st = settings(); want = {"code": st.get("open_with_claude", True), "desktop": st.get("open_with_desktop", True)}
        prev = step(prev, want=want)
