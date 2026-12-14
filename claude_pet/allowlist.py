"""Cansaco de permissao: conta quantas vezes voce aprovou o mesmo comando seguro e oferece liberar de vez NAQUELE projeto.
A regra vai para <projeto>/.claude/settings.local.json (permissions.allow), o mesmo mecanismo do proprio Claude Code. So comandos conhecidos e seguros."""
import json, os, pathlib, re

CONF = pathlib.Path(os.environ.get("XDG_CONFIG_HOME") or pathlib.Path.home() / ".config") / "claude-pet" / "allowlist.json"
THRESHOLD = 5
SAFE_FIRST = {"npm", "pnpm", "yarn", "pytest", "uv", "cargo", "go", "make", "tsc", "eslint", "ruff", "mypy", "ls", "pwd"}
SAFE_GIT = {"status", "diff", "log", "branch", "show", "fetch"}
BAD = re.compile(r"[;&|`$<>]|\brm\b|\bsudo\b|\bcurl\b|\bwget\b|\bchmod\b|\bdd\b|\bpush\b|--force|\bpublish\b|\bdeploy\b|\binstall\b\s+-g")

def rule_for(tool: str, detail: str) -> str:
    """Regra de permissao do Claude Code (ex.: 'Bash(npm test:*)') ou '' se nao for um comando que vale liberar."""
    if tool != "Bash" or not detail or BAD.search(detail):
        return ""
    toks = detail.strip().split()
    if not toks:
        return ""
    if toks[0] == "git":
        return f"Bash(git {toks[1]}:*)" if len(toks) > 1 and toks[1] in SAFE_GIT else ""
    if toks[0] in SAFE_FIRST:
        return f"Bash({toks[0]} {toks[1]}:*)" if len(toks) > 1 and not toks[1].startswith("-") and toks[0] not in ("ls", "pwd") else f"Bash({toks[0]}:*)"
    return ""

def _load() -> dict:
    try:
        return json.loads(CONF.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}

def _save(d: dict):
    try:
        CONF.parent.mkdir(parents=True, exist_ok=True); CONF.write_text(json.dumps(d), encoding="utf-8")
    except OSError:
        pass

def record(cwd: str, rule: str) -> bool:
    """Conta uma aprovacao. True quando chegou a hora de oferecer (atingiu o limite e nao foi recusado antes)."""
    d = _load(); k = f"{cwd}|{rule}"; e = d.setdefault(k, {"n": 0, "no": False, "done": False})
    e["n"] += 1; _save(d)
    return e["n"] >= THRESHOLD and not e["no"] and not e["done"]

def decline(cwd: str, rule: str):
    d = _load(); d.setdefault(f"{cwd}|{rule}", {"n": 0, "no": False, "done": False})["no"] = True; _save(d)

def apply(cwd: str, rule: str) -> bool:
    """Grava a regra em .claude/settings.local.json do projeto (sem apagar nada que ja esteja la)."""
    p = pathlib.Path(cwd) / ".claude" / "settings.local.json"
    try:
        data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        allow = data.setdefault("permissions", {}).setdefault("allow", [])
        if rule not in allow:
            allow.append(rule)
        p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except (OSError, ValueError, AttributeError):
        return False
    d = _load(); d.setdefault(f"{cwd}|{rule}", {"n": 0, "no": False, "done": False})["done"] = True; _save(d)
    return True
