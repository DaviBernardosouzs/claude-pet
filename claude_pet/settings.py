"""Preferencias do pet, salvas em ~/.config/claude-pet/settings.json."""
import json, os, pathlib
from dataclasses import asdict, dataclass, field

PATH = pathlib.Path(os.environ.get("XDG_CONFIG_HOME") or pathlib.Path.home() / ".config") / "claude-pet" / "settings.json"

@dataclass
class Settings:
    accessory: str = "none"      # none | wizard | nightcap | coffee
    theme: str = "claude"        # claude | rosa | azul | verde | roxo | grafite
    scale: int = 3               # pixels de tela por celula do sprite (2..5)
    walk: bool = True            # anda pela tela
    follow: bool = False         # segue o cursor
    react: bool = True           # reage ao Claude Code (animacoes e balao)
    auto_minimize: bool = True   # minimiza o chat ao clicar fora
    shadow: bool = True          # sombra no chao
    sleep_min: int = 2           # dorme apos N min parado; 0 = nunca
    notify: bool = True          # notificacao do sistema: tarefa longa terminou / preciso de voce
    night_sleep: bool = True     # dorme depois de 30 s parado entre 22h e 6h
    affection: bool = True       # reage com carinho quando o mouse para em cima
    model: str = ""              # alias ou nome completo do modelo; vazio = padrao do Claude Code
    chrome: bool = True          # liga o Claude in Chrome nos chats do pet
    perm_mode: str = ""           # "" | manual | acceptEdits | plan
    workdir: str = ""            # pasta padrao dos chats; vazio = sua pasta pessoal
    onboarded: bool = False      # ja passou pelo assistente de primeiros passos
    ask_box: bool = True         # caixa Sim/Nao no bichinho quando o Claude pede permissao
    launch_mode: str = "with-claude"   # with-claude: so abre quando o Claude Code ou o Desktop abrem | login: abre junto com o computador
    open_with_claude: bool = True      # abrir quando o Claude Code abrir
    open_with_desktop: bool = True     # abrir quando o Claude Desktop abrir
    quit_with_claude: bool = True      # fechar sozinho depois que o Claude fecha (so se ele abriu por causa do Claude e nao ha tarefa rodando)
    use_decisions: bool = True   # soma as decisoes do projeto ao prompt das conversas (poucos tokens fixos)
    auto_review: bool = False    # revisa o resultado dos agentes com o Haiku sozinho (gasta poucos tokens; desligado por padrao)
    clip_watch: bool = False     # avisa quando voce copia um erro (le o clipboard enquanto o pet roda; desligado por padrao)
    idle_min: int = 2            # minutos parado para um agente 'so quando eu estiver parado' comecar
    auto_isolate: bool = True    # agente que cai no mesmo repositorio de outro roda numa copia isolada (git worktree)
    pinned: list = field(default_factory=list)      # ids de conversas fixadas no topo das Recentes
    mcp_off: list = field(default_factory=list)     # MCPs desligados nos chats do pet (o Claude Code em si nao muda)

    @classmethod
    def load(cls) -> "Settings":
        try:
            d = json.loads(PATH.read_text(encoding="utf-8"))
            return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})
        except (OSError, ValueError, TypeError):
            return cls()

    def save(self):
        PATH.parent.mkdir(parents=True, exist_ok=True)
        PATH.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
