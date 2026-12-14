## Novidades da 1.0.1

- **Pacote autônomo**: Python e Qt vão dentro; nada para instalar por fora.
- **Tema ao vivo** (sem reiniciar) e o tema **Alto contraste**.
- **Inglês** na interface (Botão direito > Idioma).
- **Chat**: copiar e editar a sua mensagem, rascunho salvo por projeto, soltar uma pasta para trocar de projeto, janela comum redimensionável.
- **Humor do bichinho** ao longo do dia, bom dia, alerta de gasto diário, pergunta rápida pelo balão e notas rápidas.
- **Projeto novo a partir de modelo** e **commit em um clique**.
- **Plugins recomendados** na primeira vez (você escolhe): Diagram Design, REA e Humanizer.
- **Cérebro local nativo:** o pet cria um vault Obsidian com a memória do Claude em notas pequenas e ligadas, com índice curto, grafo configurado e dados pessoais de fora. Botão direito > Cérebro, ou `claude-pet brain export`.
- **Alerta de ordens escondidas** (injeção de prompt) em arquivos que o Claude lê e em anexos, **alerta de segredos** em mensagens e commits, **Desfazer no chat** e **«Cansou de aprovar?»**.
- **Aviso de versão nova** com download conferido pela soma SHA-256, reportar problema com diagnóstico sem dados pessoais, modo demonstração e acessibilidade (leitor de tela, teclado, reduzir movimento).

## Instalar

Baixe o pacote do seu sistema abaixo, extraia e rode o instalador (ele conecta o pet ao seu Claude Code, liga o início automático e abre o pet):

| Sistema | Arquivo | Como |
|---|---|---|
| Linux | `claude-pet-*-linux.tar.gz` | extraia e rode `./install-linux.sh` |
| macOS | `claude-pet-*-macos.tar.gz` | extraia e dê dois cliques em `install-macos.command` |
| Windows | `claude-pet-*-windows.zip` | extraia e dê dois cliques em `install-windows.cmd` |

O pacote já traz tudo o que o pet precisa: **não é preciso instalar Python**. O instalador pergunta antes de baixar qualquer coisa (o Claude Code, se faltar) e pode rodar sem perguntas com `--yes` (`-Yes` no Windows).
`SHA256SUMS.txt` traz as somas de verificação dos arquivos. O `.whl` serve para `pip install` direto.

Cada pacote é testado, antes de publicar, instalando numa máquina real do próprio sistema (Linux, macOS e Windows).
