"""Instala/remove os hooks do claude-pet em ~/.claude/settings.json (com backup)."""
import json, pathlib, shutil, sys

SETTINGS = pathlib.Path.home() / ".claude" / "settings.json"
HOOK = pathlib.Path(__file__).resolve().parent / "hook.py"
EVENTS = ["SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "PostToolUseFailure", "PreCompact",
          "PermissionRequest", "Notification", "Stop", "StopFailure", "SessionEnd"]
TIMEOUTS = {"PermissionRequest": 70}        # espera o Sim/Nao (55 s) antes de devolver ao terminal
MATCHERS = {"PostToolUse": "Bash"}      # PostToolUse so para Bash (testes); evita um processo por ferramenta
MARK = "claude_pet/hook.py"

def _cmd() -> str:
    return f"python3 {HOOK}"

def _load():
    return json.loads(SETTINGS.read_text()) if SETTINGS.exists() else {}

def _save(d):
    SETTINGS.write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n")

def _ours(entry) -> bool:
    return any(MARK in h.get("command", "") for h in entry.get("hooks", []))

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

def run(arg: str):
    {"install-hooks": install, "uninstall-hooks": uninstall, "status": status}[arg]()
