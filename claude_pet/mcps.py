"""MCPs (conexoes) do Claude Code: lista pelo proprio `claude mcp list`, liga/desliga no pet e adiciona servidores do catalogo."""
import re
from dataclasses import dataclass

LINE = re.compile(r"^(?P<name>.+?):\s+(?P<target>.*?)\s+-\s+(?P<mark>\S+)\s+(?P<status>.*)$")

@dataclass
class Mcp:
    name: str
    target: str = ""
    state: str = "unknown"        # connected | needs-auth | failed | off | pending | unknown
    status: str = ""

    @property
    def title(self) -> str:
        """Nome para mostrar: sem os prefixos tecnicos ('claude.ai ', 'plugin:grupo:')."""
        if self.name.startswith("claude.ai "):
            return self.name[len("claude.ai "):]
        if self.name.startswith("plugin:"):
            parts = self.name.split(":")
            return parts[-1].title() if len(parts) > 2 else self.name[7:]
        return self.name

    @property
    def kind(self) -> str:
        if self.name.startswith("claude.ai "): return "conector do claude.ai"
        if self.name.startswith("plugin:"): return "plugin"
        return "seu"

    @property
    def removable(self) -> bool:
        return self.kind == "seu"

    @property
    def configured(self) -> bool:
        return self.state != "off"

def parse_list(text: str) -> list:
    """Le a saida do `claude mcp list` (uma linha por servidor: `nome: destino - marca estado`)."""
    out = []
    for raw in text.splitlines():
        m = LINE.match(raw.strip())
        if not m:
            continue
        mark, status = m["mark"], m["status"].strip()
        low = status.lower()
        state = ("connected" if mark == "✔" or "connected" == low else
                 "needs-auth" if "auth" in low else
                 "off" if "not configured" in low else
                 "pending" if mark == "⏸" or "pending" in low else
                 "failed" if mark in ("✗", "✘") or "fail" in low else "unknown")
        out.append(Mcp(m["name"].strip(), m["target"].strip(), state, status))
    return out

def tool_prefix(name: str) -> str:
    """Prefixo das ferramentas desse servidor no Claude Code (`mcp__<nome>`), com tudo que nao e letra/numero trocado por _."""
    return "mcp__" + re.sub(r"[^a-zA-Z0-9_-]", "_", name)

def disallowed(off: list) -> list:
    return [tool_prefix(n) for n in off]

STATE_LABEL = {"connected": "conectado", "needs-auth": "precisa entrar", "failed": "não conectou", "off": "não configurado", "pending": "aguardando aprovação", "unknown": "—"}
STATE_COLOR = {"connected": "#6fbf73", "needs-auth": "#e5b94e", "failed": "#e5484d", "off": "#6b6962", "pending": "#e5b94e", "unknown": "#9c9a92"}

# Servidores populares que voce pode adicionar (cada um roda um pacote npm no seu computador: o pet mostra o comando e pede confirmacao)
CATALOG = [
    ("context7", "Documentação atualizada de bibliotecas, direto no chat (Upstash).", ["npx", "-y", "@upstash/context7-mcp"]),
    ("sequential-thinking", "Raciocínio em etapas para problemas complexos (servidor oficial do projeto MCP).", ["npx", "-y", "@modelcontextprotocol/server-sequential-thinking"]),
    ("playwright", "Controla um navegador de teste: abrir páginas, clicar, tirar prints (Microsoft).", ["npx", "-y", "@playwright/mcp@latest"]),
    ("memory", "Memória em grafo de conhecimento entre conversas (servidor oficial do projeto MCP).", ["npx", "-y", "@modelcontextprotocol/server-memory"]),
]

def add_args(name: str, cmd: list) -> list:
    return ["mcp", "add", "-s", "user", name, "--"] + cmd
