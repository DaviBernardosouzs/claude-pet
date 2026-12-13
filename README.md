# claude-pet

Mascote do Claude Code que anda pela base da tela, te segue e abre um mini chat do Claude ao clicar.

## Rodar
```bash
uv sync
uv run claude-pet
```
No Wayland (KDE) roda via XWayland (`QT_QPA_PLATFORM=xcb`) para poder se posicionar livremente.

## Uso
- Clique no bichinho: abre/fecha o mini chat (`claude -p` em streaming, mantém a sessão).
- Arrastar: move; ao soltar ele volta ao chão.
- Botão direito: me seguir, abrir chat, abrir no terminal, sair.
- Botão "Terminal" no chat: abre o `claude` completo no Konsole retomando a mesma sessão.
- Sem interação por 2 min, ele dorme.
- Estados no chat: pensando (`thinking`), respondendo (`typing`), terminou (`done`), falha (`error`).

## Sem caixa atrás dele (KDE com Better Blur DX)
A janela não usa transparência: o formato dela é o contorno do sprite (máscara XShape), e o clique só pega no corpo.
Mesmo assim o efeito **Better Blur DX** desfoca janelas fora da lista. Adicione a classe `claude-pet` em
`~/.config/kwinrc`, seção `[Effect-better-blur-dx]`, chave `WindowClasses` (separada por `\n`), e recarregue o efeito:
```bash
qdbus6 org.kde.KWin /Effects org.kde.kwin.Effects.unloadEffect better_blur_dx
qdbus6 org.kde.KWin /Effects org.kde.kwin.Effects.loadEffect better_blur_dx
```

## Animações
O mascote é desenhado em grade de pixels, sem contorno preto, em `tools/build_sprites.py`.
`python3 tools/build_sprites.py` gera `assets/anim/*.json` (quadros + linha do tempo).
Estados: `idle`, `idle-breathe`, `idle-look-around`, `walking`, `greeting`, `waiting-for-you`,
`done`, `error`, `thinking` (balão), `typing` (notebook), `reading` e `asleep` (deitado sob o livro).
`tools/trace.py` traça uma imagem de pixel art ampliada para uma grade limpa.

## Pendente
- Modo "ouvir" por voz (transcrição fora do notebook, no shaco-pc).
- Janela de chat completo (hoje: mini chat + terminal).
- Reagir aos hooks do Claude Code (ler arquivo, rodar teste etc.).
- Iniciar junto com o KDE.
