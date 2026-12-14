#!/usr/bin/env python3
"""Hook do Claude Code -> avisa o claude-pet por um socket unix local.

Excecao unica a "nunca imprime": o evento PermissionRequest espera a resposta Sim/Nao do pet
(ate ASK_TIMEOUT s) e entao imprime a decisao no formato do Claude Code; sem resposta, nao imprime nada
e a pergunta segue normal no terminal.

So biblioteca padrao e saida silenciosa: o stdout de alguns hooks entra no contexto do Claude,
entao este script NUNCA imprime nada e sempre sai com 0, mesmo sem o pet rodando.
Enviamos so o nome da ferramenta e um trecho curto (nome do arquivo ou comando), nunca conteudo.
"""
import json, os, re, socket, sys
from urllib.parse import urlparse

ASK_TIMEOUT = 55.0

IS_WIN = sys.platform.startswith("win")

def sock_path() -> str:
    """Mesmo endereco do pet (ver plat.py; copiado aqui porque o hook roda sozinho, so com a biblioteca padrao)."""
    if IS_WIN:
        return r"\\.\pipe\claude-pet"
    base = os.environ.get("XDG_RUNTIME_DIR") or __import__("tempfile").gettempdir()
    return os.path.join(base, "claude-pet.sock" if os.environ.get("XDG_RUNTIME_DIR") else f"claude-pet-{os.getuid()}.sock")

class Pipe:
    """Pipe nomeado do Windows com a mesma interface minima de um socket."""
    def __init__(self, path):
        self.f = open(path, "r+b", buffering=0)
    def settimeout(self, _): pass
    def connect(self, _): pass
    def sendall(self, b): self.f.write(b)
    def recv(self, n): return self.f.read(n) or b""
    def close(self): self.f.close()

def connect(timeout: float):
    """-> objeto com sendall/recv/close ligado ao pet (levanta OSError se o pet nao esta aberto)."""
    if IS_WIN:
        return Pipe(sock_path())
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(0.5); s.connect(sock_path()); s.settimeout(timeout)
    return s

def short(s: str, n: int = 38) -> str:
    s = " ".join(str(s).split())
    return s if len(s) <= n else s[: n - 1] + "…"

def describe(tool: str, inp: dict) -> str:
    base = lambda p: os.path.basename(str(p or "")) or str(p or "")
    if tool in ("Read", "NotebookRead"):
        return "Lendo " + short(base(inp.get("file_path")))
    if tool in ("Edit", "MultiEdit", "NotebookEdit"):
        return "Editando " + short(base(inp.get("file_path") or inp.get("notebook_path")))
    if tool == "Write":
        return "Escrevendo " + short(base(inp.get("file_path")))
    if tool in ("Grep", "Glob"):
        return "Procurando " + short(inp.get("pattern", ""), 28)
    if tool == "Bash":
        return "$ " + short(inp.get("command", ""), 34)
    if tool in ("WebSearch", "WebFetch"):
        return "Pesquisando na web"
    if tool in ("Task", "Agent"):
        return "Chamando um ajudante"
    if tool.startswith("mcp__"):
        parts = tool.split("__")
        who = "Chrome" if "chrome" in parts[1] else parts[1]
        detail = inp.get("url") or inp.get("query") or inp.get("text") or inp.get("action") or ""
        return f"{who}: {parts[-1]}" + (f" {short(str(detail), 26)}" if detail else "")
    return short(tool)

TEST_WORDS = ("npm test", "npm run test", "pnpm test", "yarn test", "vitest", "jest", "pytest", "go test", "cargo test",
              "mvn test", "gradle test", "phpunit", "rspec", "npm run typecheck", "tsc --noemit", "npm run lint", "npm run build")

def is_test(tool: str, inp: dict) -> bool:
    return tool == "Bash" and any(w in str(inp.get("command", "")).lower() for w in TEST_WORDS)

DANGER_CMD = re.compile(
    r"(\brm\s+(-[a-zA-Z]*[rf][a-zA-Z]*\s)|\bsudo\b|\bmkfs|\bdd\s+if=|\bchmod\s+-R\s+7|\bchown\s+-R|:\(\)\s*\{|"
    r"(curl|wget)[^|;]*\|\s*(ba)?sh|git\s+push[^;&|]*(--force|\s-f\b)|git\s+reset\s+--hard|git\s+clean\s+-[a-z]*f|"
    r"drop\s+(database|table)|truncate\s+table|>\s*/dev/sd|\bshutdown\b|\breboot\b|\bkill\s+-9\s+1\b)", re.I)
DANGER_PATH = ("/etc/", "/boot/", "/usr/", "/.ssh/", "/.gnupg/", "/.claude/settings", "/.aws/", "/.config/systemd")

def ask_summary(tool: str, inp: dict):
    """(pergunta curta, detalhe, perigoso)"""
    base = lambda p: os.path.basename(str(p or "")) or str(p or "")
    path = str(inp.get("file_path") or inp.get("notebook_path") or "")
    danger = any(d in path for d in DANGER_PATH)
    if tool == "Bash":
        cmd = " ".join(str(inp.get("command", "")).split())
        low = cmd.lower()
        if re.match(r"git\s+push", low): q = "Enviar para o repositório (git push)?"
        elif re.match(r"(npm|pnpm|yarn)\s+(i|install|add)\b|pip3?\s+install|uv\s+(add|pip)|apt|pacman|yay", low): q = "Instalar pacotes?"
        elif re.match(r"rm\s", low): q = "Apagar arquivos?"
        elif re.match(r"(npm|pnpm|yarn)\s+(run\s+)?(test|build|lint|typecheck)|pytest|vitest|jest", low): q = "Rodar os testes/build?"
        elif re.match(r"git\s", low): q = "Rodar um comando git?"
        elif re.match(r"(curl|wget)\b", low): q = "Baixar algo da internet?"
        else: q = f"Rodar «{short(cmd, 34)}»?"
        return q, short(cmd, 110), bool(DANGER_CMD.search(cmd))
    if tool in ("Edit", "MultiEdit", "NotebookEdit"): return f"Editar {short(base(path), 36)}?", short(path, 90), danger
    if tool == "Write": return f"Criar ou sobrescrever {short(base(path), 28)}?", short(path, 90), danger
    if tool == "Read": return f"Ler {short(base(path), 36)}?", short(path, 90), danger
    if tool == "WebFetch":
        host = urlparse(str(inp.get("url", ""))).netloc or str(inp.get("url", ""))
        return f"Abrir {short(host, 34)}?", short(str(inp.get("url", "")), 100), False
    if tool == "WebSearch": return "Pesquisar na web?", short(str(inp.get("query", "")), 100), False
    if tool in ("Task", "Agent"): return "Chamar um ajudante?", short(str(inp.get("description", "")), 100), False
    if tool.startswith("mcp__"):
        _, srv, *rest = tool.split("__")
        who = "o Chrome" if "chrome" in srv else srv
        det = inp.get("url") or inp.get("query") or inp.get("text") or inp.get("action") or ""
        return f"Usar {who}: {'__'.join(rest)}?", short(str(det), 100), False
    return f"Permitir {short(tool, 30)}?", "", False

def ask_pet(msg: dict) -> str:
    """Envia a pergunta ao pet e espera 'allow' | 'deny' | '' (sem resposta = decidir no terminal)."""
    try:
        s = connect(ASK_TIMEOUT)
        s.sendall((json.dumps(msg, ensure_ascii=False) + "\n").encode())
        buf = b""
        while b"\n" not in buf:
            chunk = s.recv(4096)
            if not chunk: break
            buf += chunk
        s.close()
        return json.loads(buf.decode().splitlines()[0]).get("decision", "")
    except Exception:
        return ""

def ask_enabled() -> bool:
    try:
        cfg = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "claude-pet", "settings.json")
        return bool(json.load(open(cfg, encoding="utf-8")).get("ask_box", True))
    except Exception:
        return True

def _cache_dir() -> str:
    return os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "claude-pet")

def launched_recently(seconds: float = 25.0) -> bool:
    import time
    try:
        return time.time() - os.path.getmtime(os.path.join(_cache_dir(), "launched")) < seconds
    except OSError:
        return False

def mark_launched():
    try:
        os.makedirs(_cache_dir(), exist_ok=True)
        with open(os.path.join(_cache_dir(), "launched"), "w") as f:
            f.write("1")
    except OSError:
        pass

def parent_is_background() -> bool:
    """Linux: o claude que disparou o hook foi aberto com -p/--print (script, agente)? Entao nao abre o pet por causa dele."""
    try:
        with open(f"/proc/{os.getppid()}/cmdline", "rb") as f:
            a = f.read().replace(b"\0", b" ").decode("utf-8", "replace")
        return bool(re.search(r"(^|\s)(-p|--print|--bg|--background)(\s|$)", a)) or "stream-json" in a
    except OSError:
        return False

def maybe_launch_pet():
    """SessionStart: se o pet nao esta aberto e voce quer que abra junto com o Claude Code, abre (uma vez, sem esperar)."""
    try:
        cfg = json.load(open(os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "claude-pet", "settings.json"), encoding="utf-8"))
    except (OSError, ValueError):
        cfg = {}
    if not cfg.get("open_with_claude", True) or launched_recently() or parent_is_background():
        return
    try:
        connect(0.2).close(); return                       # ja esta aberto
    except Exception:
        pass
    import subprocess
    env = dict(os.environ); env["CLAUDE_PET_BY_WATCHER"] = "1"; mark_launched()
    try:
        if getattr(sys, "frozen", False):                     # pacote autonomo: o executavel do pet fica ao lado deste
            exe = os.path.join(os.path.dirname(sys.executable), "claude-pet-gui.exe" if IS_WIN else "claude-pet")
            subprocess.Popen([exe], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             **({"creationflags": 0x00000008 | 0x08000000} if IS_WIN else {"start_new_session": True}))
        elif IS_WIN:
            pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
            subprocess.Popen([pyw if os.path.exists(pyw) else sys.executable, "-m", "claude_pet"], env=env, creationflags=0x00000008 | 0x08000000,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            subprocess.Popen([sys.executable, "-m", "claude_pet"], env=env, start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass

def main():
    if os.environ.get("CLAUDE_PET_CHILD"):
        return  # o proprio chat do pet nao deve disparar o pet
    try:
        d = json.load(sys.stdin)
    except Exception:
        return
    ev = d.get("hook_event_name", "")
    if ev == "SessionStart":
        maybe_launch_pet()
    msg = {"event": ev, "session": str(d.get("session_id", ""))[:8], "cwd": os.path.basename(d.get("cwd", "") or "")}
    if ev == "PreToolUse":
        tool = d.get("tool_name", "")
        msg["tool"] = tool
        msg["text"] = describe(tool, d.get("tool_input") or {})
        if tool == "Read" and isinstance((d.get("tool_input") or {}).get("file_path"), str):
            msg["path"] = d["tool_input"]["file_path"][:400]          # so no socket local: o pet olha o arquivo no PC, atras de ordens escondidas
    elif ev == "Notification":
        msg["text"] = short(d.get("message", "Preciso de você"), 60)
        msg["kind"] = str(d.get("notification_type", ""))
    elif ev == "PostToolUseFailure":
        if d.get("is_interrupt"):
            return                                  # voce interrompeu: nao e falha
        tool = d.get("tool_name", "")
        msg["tool"] = tool
        msg["text"] = describe(tool, d.get("tool_input") or {})
        msg["err"] = short(str(d.get("error", "")).splitlines()[0] if d.get("error") else "", 48)
        msg["test"] = is_test(tool, d.get("tool_input") or {})
    elif ev == "PostToolUse":
        tool = d.get("tool_name", "")
        if not is_test(tool, d.get("tool_input") or {}):
            return                                  # so avisamos testes que passaram; o resto seria ruido
        msg["tool"] = tool
        msg["text"] = describe(tool, d.get("tool_input") or {})
        msg["test"] = True
    elif ev == "PermissionRequest":
        if not ask_enabled():
            return
        q, detail, danger = ask_summary(d.get("tool_name", ""), d.get("tool_input") or {})
        msg.update({"ask": True, "id": str(os.getpid()), "question": q, "detail": detail, "danger": danger})
        decision = ask_pet(msg)
        if decision in ("allow", "deny"):
            dec = {"behavior": "allow"} if decision == "allow" else {"behavior": "deny", "message": "Recusado pelo claude-pet"}
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": dec}}))
        return
    elif ev == "PreCompact":
        msg["text"] = str(d.get("trigger", ""))
    elif ev == "StopFailure":
        msg["text"] = short(str(d.get("error") or d.get("message") or "falha da API"), 60)
    try:
        s = connect(0.3)
        s.sendall((json.dumps(msg, ensure_ascii=False) + "\n").encode())
        s.close()
    except Exception:
        pass

if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
