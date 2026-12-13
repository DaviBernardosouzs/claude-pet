"""Chamadas de apoio do pet ao Claude (melhorar prompt, mensagem de commit): enxutas e contadas.

Regra do projeto: o pet nao gasta token por existir. So gasta quando voce pede (clicar em ✨, confirmar um commit, usar o chat),
e as chamadas de apoio rodam SEM carregar plugins, skills, MCPs, hooks e CLAUDE.md (medido: ~16x menos tokens que um `claude` completo).
"""
import json, os, pathlib, tempfile, time
from PySide6.QtCore import QObject, QProcess, QProcessEnvironment

LEDGER = pathlib.Path(os.environ.get("XDG_DATA_HOME") or pathlib.Path.home() / ".local" / "share") / "claude-pet" / "helper-usage.json"

# Sem MCPs, sem slash commands/skills e sem fontes de configuracao (nada de plugins, hooks nem CLAUDE.md). O login continua valendo.
LEAN = ["--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}', "--disable-slash-commands", "--setting-sources", ""]
BASE = ["--no-chrome", "--tools", "", "--no-session-persistence", "--output-format", "json"]

def record(kind: str, usage: dict, cost: float):
    try:
        rows = json.loads(LEDGER.read_text(encoding="utf-8")) if LEDGER.exists() else []
    except (OSError, ValueError):
        rows = []
    tok = int(usage.get("input_tokens", 0)) + int(usage.get("cache_creation_input_tokens", 0)) + int(usage.get("cache_read_input_tokens", 0)) + int(usage.get("output_tokens", 0))
    rows.append({"t": time.time(), "kind": kind, "tokens": tok, "cost": cost})
    try:
        LEDGER.parent.mkdir(parents=True, exist_ok=True); LEDGER.write_text(json.dumps(rows[-500:]), encoding="utf-8")
    except OSError:
        pass

def totals() -> dict:
    """{'calls': n, 'tokens': n, 'cost': US$} de todas as chamadas de apoio ja feitas."""
    try:
        rows = json.loads(LEDGER.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        rows = []
    return {"calls": len(rows), "tokens": sum(r.get("tokens", 0) for r in rows), "cost": sum(r.get("cost", 0.0) for r in rows)}

def parse(raw: str):
    """-> (texto, usage, custo) da saida de `claude -p --output-format json`; texto vazio se falhou."""
    try:
        d = json.loads(raw)
    except (ValueError, TypeError):
        return "", {}, 0.0
    if d.get("is_error"):
        return "", d.get("usage") or {}, float(d.get("total_cost_usd") or 0.0)
    return str(d.get("result") or "").strip(), d.get("usage") or {}, float(d.get("total_cost_usd") or 0.0)

def quick(parent: QObject, kind: str, prompt: str, done, model: str = "haiku"):
    """Roda uma pergunta curta, enxuta, e chama done(texto). Registra o gasto no contador."""
    p = QProcess(parent)
    env = QProcessEnvironment.systemEnvironment(); env.insert("CLAUDE_PET_CHILD", "1"); p.setProcessEnvironment(env)
    p.setWorkingDirectory(tempfile.gettempdir())            # pasta neutra: nada de projeto, nada de pedido de confianca
    def fin(code, _s, p=p):
        try:
            out = bytes(p.readAllStandardOutput()).decode("utf-8", "replace")
            p.deleteLater()
        except RuntimeError:
            return
        text, usage, cost = parse(out) if code == 0 else ("", {}, 0.0)
        if usage:
            record(kind, usage, cost)
        done(text)
    p.finished.connect(fin)
    p.start("claude", ["-p", prompt, "--model", model] + BASE + LEAN)
    p.closeWriteChannel()
    return p
