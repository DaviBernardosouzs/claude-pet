"""Conta do Claude Code: o pet nao guarda senha nem token. Quem faz o login e o proprio `claude`; aqui so se consulta o estado."""
import json, shutil, subprocess, sys
from dataclasses import dataclass

from .term import open_in_terminal

if sys.platform.startswith("win"):
    INSTALL_HELP = [("Instalador oficial (PowerShell)", "irm https://claude.ai/install.ps1 | iex"),
                    ("Ou com npm", "npm install -g @anthropic-ai/claude-code")]
else:
    INSTALL_HELP = [("Instalador oficial (Linux e macOS)", "curl -fsSL https://claude.ai/install.sh | bash"),
                    ("Ou com npm", "npm install -g @anthropic-ai/claude-code")]

@dataclass
class Account:
    installed: bool = False
    version: str = ""
    logged_in: bool = False
    method: str = ""        # claude.ai (assinatura) | console (API) | ...
    plan: str = ""          # pro, max, team...
    email: str = ""
    org: str = ""
    error: str = ""

    @property
    def method_label(self) -> str:
        return {"claude.ai": "assinatura Claude", "console": "API (Console)"}.get(self.method, self.method or "—")

    @property
    def plan_label(self) -> str:
        return self.plan.capitalize() if self.plan else ""

def mask_email(e: str) -> str:
    if "@" not in e:
        return e
    user, _, dom = e.partition("@")
    return (user[:2] + "…" if len(user) > 2 else user) + "@" + dom

def parse_status(raw: str) -> Account:
    """Converte a saida de `claude auth status --json` (campos ausentes viram vazio)."""
    try:
        d = json.loads(raw)
    except (ValueError, TypeError):
        return Account(installed=True, error="resposta inválida do claude auth status")
    return Account(installed=True, logged_in=bool(d.get("loggedIn")), method=str(d.get("authMethod") or ""),
                   plan=str(d.get("subscriptionType") or ""), email=str(d.get("email") or ""), org=str(d.get("orgName") or ""))

def status(timeout: int = 15) -> Account:
    exe = shutil.which("claude")
    if not exe:
        return Account(installed=False)
    ver = ""
    try:
        ver = subprocess.run([exe, "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout).stdout.strip().split(" ")[0]
        r = subprocess.run([exe, "auth", "status", "--json"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
        acc = parse_status(r.stdout) if r.stdout.strip() else Account(installed=True, error=(r.stderr or "sem resposta").strip()[:200])
    except (OSError, subprocess.SubprocessError) as e:
        acc = Account(installed=True, error=str(e)[:200])
    acc.version = ver
    return acc

def login(kind: str = "claudeai") -> bool:
    """Abre `claude auth login` num terminal (abre o navegador; se precisar de codigo, a pessoa cola ali)."""
    flag = {"claudeai": "--claudeai", "console": "--console", "sso": "--sso"}.get(kind, "--claudeai")
    return open_in_terminal(["claude", "auth", "login", flag])

def logout() -> bool:
    try:
        return subprocess.run(["claude", "auth", "logout"], capture_output=True, timeout=20).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False
