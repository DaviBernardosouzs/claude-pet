#!/usr/bin/env python3
"""Hook do Claude Code -> avisa o claude-pet por um socket unix local.

So biblioteca padrao e saida silenciosa: o stdout de alguns hooks entra no contexto do Claude,
entao este script NUNCA imprime nada e sempre sai com 0, mesmo sem o pet rodando.
Enviamos so o nome da ferramenta e um trecho curto (nome do arquivo ou comando), nunca conteudo.
"""
import json, os, socket, sys

def sock_path() -> str:
    return os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", "claude-pet.sock")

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
    return short(tool)

TEST_WORDS = ("npm test", "npm run test", "pnpm test", "yarn test", "vitest", "jest", "pytest", "go test", "cargo test",
              "mvn test", "gradle test", "phpunit", "rspec", "npm run typecheck", "tsc --noemit", "npm run lint", "npm run build")

def is_test(tool: str, inp: dict) -> bool:
    return tool == "Bash" and any(w in str(inp.get("command", "")).lower() for w in TEST_WORDS)

def main():
    if os.environ.get("CLAUDE_PET_CHILD"):
        return  # o proprio chat do pet nao deve disparar o pet
    try:
        d = json.load(sys.stdin)
    except Exception:
        return
    ev = d.get("hook_event_name", "")
    msg = {"event": ev, "session": str(d.get("session_id", ""))[:8], "cwd": os.path.basename(d.get("cwd", "") or "")}
    if ev == "PreToolUse":
        tool = d.get("tool_name", "")
        msg["tool"] = tool
        msg["text"] = describe(tool, d.get("tool_input") or {})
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
    elif ev == "PreCompact":
        msg["text"] = str(d.get("trigger", ""))
    elif ev == "StopFailure":
        msg["text"] = short(str(d.get("error") or d.get("message") or "falha da API"), 60)
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(0.3)
        s.connect(sock_path())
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
