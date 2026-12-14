"""Instala/remove os hooks do claude-pet em ~/.claude/settings.json (com backup)."""
import json, pathlib, shutil, sys

from . import account, system

SETTINGS = pathlib.Path.home() / ".claude" / "settings.json"
HOOK = pathlib.Path(__file__).resolve().parent / "hook.py"
EVENTS = ["SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "PostToolUseFailure", "PreCompact",
          "PermissionRequest", "Notification", "Stop", "StopFailure", "SessionEnd"]
TIMEOUTS = {"PermissionRequest": 70}        # espera o Sim/Nao (55 s) antes de devolver ao terminal
MATCHERS = {"PostToolUse": "Bash"}      # PostToolUse so para Bash (testes); evita um processo por ferramenta
MARK = "claude_pet/hook.py"
MARK_EXE = "claude-pet-hook"

def _cmd() -> str:
    """Usa o proprio Python do pet (o hook so usa a biblioteca padrao): funciona em venv, pipx e uv tool."""
    if getattr(sys, "frozen", False):                  # pacote autonomo: o hook e um executavel pequeno ao lado do app (inicia rapido)
        from .launch import hook_exe
        exe = pathlib.Path(hook_exe()).as_posix()
        return f'"{exe}"' if " " in exe else exe
    py, hook = pathlib.Path(sys.executable).as_posix(), pathlib.Path(HOOK).as_posix()          # barras normais: valem no bash e no Windows
    return f'"{py}" "{hook}"' if " " in py + hook else f"{py} {hook}"

def _load():
    return json.loads(SETTINGS.read_text(encoding="utf-8")) if SETTINGS.exists() else {}

def _save(d):
    SETTINGS.parent.mkdir(parents=True, exist_ok=True)           # quem ainda nao abriu o Claude Code nao tem ~/.claude
    SETTINGS.write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

def _ours(entry) -> bool:
    return any(MARK in h.get("command", "") or MARK_EXE in h.get("command", "") for h in entry.get("hooks", []))

def install():
    bak = SETTINGS.with_name("settings.json.bak-claude-pet")
    if SETTINGS.exists() and not bak.exists():
        shutil.copy2(SETTINGS, bak)
    d = _load()
    hooks = d.setdefault("hooks", {})
    for ev in EVENTS:
        lst = [e for e in hooks.get(ev, []) if not _ours(e)]
        entry = {"hooks": [{"type": "command", "command": _cmd(), "timeout": TIMEOUTS.get(ev, 2)}]}
        if ev in MATCHERS:
            entry["matcher"] = MATCHERS[ev]
        lst.append(entry)
        hooks[ev] = lst
    _save(d)
    print(f"hooks instalados em {SETTINGS} (backup: {bak.name})")
    print("Sessões já abertas do Claude Code só passam a enviar eventos depois de reiniciadas (ou /hooks).")

def uninstall():
    d = _load()
    hooks = d.get("hooks", {})
    for ev in list(hooks):
        hooks[ev] = [e for e in hooks[ev] if not _ours(e)]
        if not hooks[ev]:
            del hooks[ev]
    if not hooks:
        d.pop("hooks", None)
    _save(d)
    print("hooks do claude-pet removidos")

def status():
    hooks = _load().get("hooks", {})
    on = [ev for ev in EVENTS if any(_ours(e) for e in hooks.get(ev, []))]
    print("instalados:", ", ".join(on) if on else "nenhum")

def hooks_installed() -> bool:
    hooks = _load().get("hooks", {})
    return all(any(_ours(e) for e in hooks.get(ev, [])) for ev in EVENTS)

def auto_sync() -> list:
    """Primeira execucao: se o Claude Code existe e ja tem conta, conecta os hooks sozinho (com backup) e devolve o que fez."""
    acc = account.status()
    if acc.installed and acc.logged_in and not hooks_installed():
        import contextlib, io
        with contextlib.redirect_stdout(io.StringIO()):
            install()
        return ["hooks"]
    return []

def install_all():
    """Tudo de uma vez: hooks no Claude Code, iniciar com o computador e entrada no menu de aplicativos."""
    install()
    system.set_autostart(True); system.install_menu_entry()
    print("iniciar com o computador: ligado")
    print("entrada no menu de aplicativos: criada")

def uninstall_all():
    uninstall(); system.set_autostart(False); system.remove_menu_entry(); system.stop_watcher()
    print("autostart e entrada no menu removidos")
    from .launch import FROZEN
    if FROZEN:
        import os
        print(f"Para tirar o app do disco, apague a pasta: {os.path.dirname(sys.executable)}")

def doctor():
    """Diagnostico para quem esta instalando: o que falta para o pet funcionar."""
    import os
    acc = account.status()
    ok = lambda b: "✓" if b else "✗"
    print(f"{ok(acc.installed)} Claude Code instalado" + (f" (v{acc.version})" if acc.version else ""))
    if not acc.installed:
        print("    instale com:", account.INSTALL_HELP[0][1])
    print(f"{ok(acc.logged_in)} Conta conectada" + (f": {account.mask_email(acc.email)} · {acc.method_label}" + (f" · plano {acc.plan_label}" if acc.plan else "") if acc.logged_in else ""))
    if acc.installed and not acc.logged_in:
        print("    entre com: claude auth login   (ou use o assistente: claude-pet setup)")
    print(f"{ok(hooks_installed())} Hooks do Claude Code (o pet reage ao que o Claude faz)" + ("" if hooks_installed() else "    -> claude-pet install"))
    print(f"{ok(system.autostart_enabled())} Inicia com o computador" + ("" if system.autostart_enabled() else "    -> claude-pet install"))
    from .computer import available as pc_available
    pc_ok, pc_why = pc_available()
    print(f"{ok(pc_ok)} Controle do PC (opcional, botão «🖱 PC» no chat)" + ("" if pc_ok else f"    -> {pc_why}"))
    from . import plat, sessions
    warn = sessions.check_recent()
    print(f"{ok(not warn)} Conversas do pet aparecem no histórico do Claude" + (f"\n    {warn}" if warn else ""))
    from . import plat
    sess = plat.name() if not plat.IS_LINUX else os.environ.get("XDG_SESSION_TYPE", "?")
    print(f"  sessão gráfica: {sess}" + (" (o pet roda via XWayland)" if sess == "wayland" else ""))
    from .term import find_terminal
    print(f"{ok(bool(find_terminal()))} Terminal encontrado para «abrir no terminal»" + (f": {find_terminal()[0]}" if find_terminal() else ""))

def run(arg: str):
    {"install-hooks": install, "uninstall-hooks": uninstall, "status": status, "install": install_all, "uninstall": uninstall_all, "doctor": doctor}[arg]()
