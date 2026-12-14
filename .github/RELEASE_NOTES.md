## Instalar

Baixe o pacote do seu sistema abaixo, extraia e rode o instalador (ele conecta o pet ao seu Claude Code, liga o início automático e abre o pet):

| Sistema | Arquivo | Como |
|---|---|---|
| Linux | `claude-pet-*-linux.tar.gz` | extraia e rode `./install-linux.sh` |
| macOS | `claude-pet-*-macos.tar.gz` | extraia e dê dois cliques em `install-macos.command` |
| Windows | `claude-pet-*-windows.zip` | extraia e dê dois cliques em `install-windows.cmd` |

Cada instalador pergunta antes de baixar qualquer coisa (Python, Claude Code) e pode rodar sem perguntas com `--yes` (`-Yes` no Windows).
`SHA256SUMS.txt` traz as somas de verificação dos arquivos. O `.whl` serve para `pip install` direto.

Cada pacote é testado, antes de publicar, instalando numa máquina real do próprio sistema (Linux, macOS e Windows).
