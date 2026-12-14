<p align="center">
  <img src="docs/hero.png" alt="O mascote do claude-pet trabalhando num notebook" width="640">
</p>

<h1 align="center">claude-pet</h1>

<p align="center">O mascote do seu Claude Code, no desktop.<br>Linux · macOS · Windows</p>

<p align="center">
  <img src="docs/mascote.gif" alt="O mascote nos seus estados: parado, andando, pensando, escrevendo código, mexendo no PC, lendo, pronto, pedindo aprovação e dormindo" width="380">
</p>

Mascote do Claude Code que anda pela base da tela, te segue, mostra o que o seu Claude está fazendo e abre um chat, agentes agendados e mais.
Projeto **não oficial**, sem vínculo com a Anthropic.

## Como é

<table>
  <tr>
    <td align="center" width="33%"><img src="docs/screens/agentes.png" alt="Aba Agentes: rodando agora, para revisar e receitas"><br><sub><b>Agentes</b>: o que roda, o que espera a sua revisão e as receitas</sub></td>
    <td align="center" width="33%"><img src="docs/screens/chat.png" alt="O chat, com a aparência do Claude"><br><sub><b>Chat</b> com a aparência do Claude, no seu Claude Code</sub></td>
    <td align="center" width="33%"><img src="docs/screens/painel.png" alt="Painel com o uso do plano e a produtividade da semana"><br><sub><b>Painel</b>: uso do plano igual ao <code>/usage</code> e a sua semana</sub></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/screens/conexoes.png" alt="Conexões (MCPs) ligadas e desligadas"><br><sub><b>Conexões</b> (MCPs): ligue só o que você usa</sub></td>
    <td align="center"><img src="docs/screens/aprovacao.png" alt="Caixa de aprovação Sim ou Não"><br><sub><b>Aprovação</b> no bichinho: Sim, Não ou «nesta sessão»</sub></td>
    <td align="center"><img src="docs/screens/aviso.png" alt="Aviso de resultado com ações"><br><sub><b>Resultado pronto</b>: ver, mesclar ou dispensar</sub></td>
  </tr>
</table>
<sub>Capturas com dados de exemplo (geradas por <code>tools/make_screenshots.py</code>); o GIF mostra as animações reais do app (<code>tools/make_gif.py</code>).</sub>

## Instalar (para qualquer pessoa)

O pet é só uma extensão leve do seu Claude Code: usa **a conta de quem estiver logada nele**, não guarda senha, token nem chave, e nada sai da máquina por conta dele.
Há um pacote para cada sistema, e ele **já traz tudo o que o pet precisa: não é preciso instalar Python** (nem nada além do próprio Claude Code). O instalador copia o app para uma pasta própria, oferece instalar o Claude Code se faltar,
conecta o pet ao seu Claude Code, liga o início automático e abre o pet. Tudo com perguntas antes de baixar qualquer coisa.

### 1. Baixar
Na aba **[Releases](../../releases/latest)** do repositório, baixe o pacote do seu sistema (o repositório é privado: é preciso estar logado no GitHub com acesso):

| Sistema | Arquivo | Requisitos |
|---|---|---|
| **Linux** | `claude-pet-<versão>-linux.tar.gz` | sessão gráfica (X11, ou Wayland com XWayland); ~60 MB no Linux, sem precisar de Python |
| **macOS** | `claude-pet-<versão>-macos.tar.gz` | macOS 12 ou mais novo; sem precisar de Python |
| **Windows** | `claude-pet-<versão>-windows.zip` | Windows 10 ou mais novo; sem precisar de Python |

O pacote é um app feito com PyInstaller (Python e Qt vão dentro, só com os módulos que o pet usa). Cada release traz também o `.whl` (para `pip install`, esse sim precisa de Python 3.11+) e o `SHA256SUMS.txt`. Cada pacote é **testado antes de publicar**, instalando numa máquina real do próprio sistema.

### 2. Instalar

**Linux**
```bash
tar xzf claude-pet-*-linux.tar.gz && cd claude-pet-*-linux
./install-linux.sh
```
**macOS**: extraia o `.tar.gz` (dois cliques) e dê dois cliques em `install-macos.command`. Se o macOS bloquear por vir da internet:
```bash
cd claude-pet-*-macos && xattr -dr com.apple.quarantine . && ./install-macos.command
```
**Windows**: extraia o `.zip` (botão direito > *Extrair tudo*) e dê dois cliques em `install-windows.cmd`. Ou, no PowerShell:
```powershell
.\install-windows.ps1
```

Opções (valem nos três): `--yes` não pergunta nada (`-Yes` no Windows), `--no-claude` não oferece instalar o Claude Code (`-NoClaude`), `--no-launch` não abre o pet no fim (`-NoLaunch`).

**O que o instalador faz** (e só isto): cria uma pasta própria para o pet (Linux `~/.local/share/claude-pet`, macOS `~/Library/Application Support/claude-pet`,
Windows `%LOCALAPPDATA%\claude-pet`); copia o app para lá; registra os hooks (um executável pequeno, `claude-pet-hook`, que inicia rápido a cada ferramenta do Claude Code) no `~/.claude/settings.json` (com backup `settings.json.bak-claude-pet`);
liga o início automático (arquivo `.desktop` no Linux, LaunchAgent e `Claude Pet.app` no macOS, atalho na pasta Inicializar no Windows); roda `claude-pet doctor`.
Se faltar o Claude Code, pergunta antes de rodar o instalador oficial dele.

### Temas da interface
Botão direito no bichinho > **Tema da interface**: Escuro (padrão), Claro, Meia-noite, Floresta, Rosa e Grafite. A escolha vale ao reiniciar o pet (ele pergunta se quer reiniciar agora). Fica em `ui_theme` no `settings.json`.

### Novidades da 1.0.1
- **Tema ao vivo** e o tema Alto contraste: botão direito > Tema da interface (sem reiniciar). **Idioma**: Português ou English.
- **Chat**: *Copiar* e *Editar* a sua mensagem; rascunho salvo por projeto; solte uma **pasta** no chat para trocar de projeto; botão direito > *Chat em janela comum* (barra de tarefas, redimensionável).
- **Bichinho**: humor ao longo do dia (animado depois de testes que passam, desanimado depois de erros seguidos, cansado depois de horas), «Bom dia!» uma vez por dia, *Reduzir movimento*.
- **Alerta de gasto**: aviso uma vez por dia quando o gasto (chat e agentes) passa do limite que você escolher.
- **Pergunta rápida** pelo balão (Haiku, sem plugins) e **Notas rápidas** que o Claude lê quando você pedir.
- **Projeto novo a partir de modelo** (Vazio, Python, Node, Site estático) e **Commitar tudo (Git)**: mensagem escrita pelo Haiku, você confirma, arquivos sensíveis ficam de fora, sem push.
- **Plugins recomendados**: na primeira vez (ou em botão direito > *Plugins recomendados…*) o pet oferece [Diagram Design](https://github.com/cathrynlavery/diagram-design), [REA](https://github.com/morluto/rea) e [Humanizer](https://github.com/blader/humanizer), todos MIT. Só instalam se você deixar marcado; vêm pelo `claude plugin`.
- **Atualização**: o pet consulta o último release uma vez por dia (desligue com `"check_updates": false`), avisa e baixa o pacote **conferindo a soma SHA-256** do `SHA256SUMS.txt`. Isso garante que o arquivo é o publicado; não é uma assinatura digital.
- **Reportar um problema**: abre uma issue já preenchida com o `claude-pet doctor`, sem o seu usuário nem suas pastas. **Modo demonstração** esconde o seu nome e pastas nos textos.
- **Acessibilidade**: nomes para leitor de tela nos botões de ícone, foco por teclado em todos os botões e a conversa selecionável pelo teclado.

### Menos dores no dia a dia (1.0.1)
- **Desfazer no chat:** antes de cada pedido o pet tira uma foto do projeto (só em pasta com git). Se o Claude mudou arquivos, aparece *↶ Desfazer N arquivo(s)* embaixo da resposta; ele só restaura o que ainda está como o Claude deixou e nunca toca em arquivo sensível. Desligue em botão direito > *Ponto de restauração…*.
- **Alerta de segredos:** a sua mensagem e os arquivos de um *Commitar tudo* são varridos atrás de chaves conhecidas (Anthropic, OpenAI, GitHub, AWS, Stripe, Slack, Google, chave privada, `password=`). O aviso nunca mostra o valor inteiro, e você decide se segue.
- **Cansou de aprovar?** Depois de 5 aprovações do mesmo comando seguro (`npm test`, `git status`, `pytest`…), o pet oferece liberar só naquele projeto, gravando em `.claude/settings.local.json`. Comandos com `rm`, `sudo`, `curl`, `push`, pipes e parecidos nunca são oferecidos.
- **Onde parei:** ao abrir um projeto com conversas antigas, a tela inicial mostra o que você pediu por último e como o Claude terminou (calculado no computador, sem gastar tokens).
- **Workflow da conversa:** botão direito > *Workflow da conversa…* mostra os passos, as ferramentas e os arquivos; copie como **Mermaid** ou salve como página HTML com o diagrama.
- **Limite do plano:** o aviso de 80% e 95% diz em quanto tempo a janela reinicia, e o menu do bichinho mostra a sessão e a semana com a contagem.
- **Passar o bastão sozinho** aos 85% de contexto (desligado por padrão).

### Cérebro local (vault Obsidian nativo)
O pet cria e cuida de um vault Obsidian no seu computador (padrão `~/Documentos/claude-brain`, ou o que estiver em `brain_path`) com a **memória do Claude Code** (`~/.claude/projects/*/memory/`) em notas pequenas e ligadas, pensado para gastar poucos tokens:
- **Notas de até ~180 palavras**, cada uma com `summary` de uma linha, tags, `type` e links para a nota anterior, a próxima e o mapa. Memórias longas viram uma nota-mãe com as partes.
- **Índice curto:** `wiki/busca-rapida.md` é uma tabela de palavras-chave para nota; os mapas `wiki/mapas/mapa-perfil|regras|projetos|referencias.md` têm uma linha por assunto. O Claude lê a tabela, abre **uma** nota e segue os links.
- **Obsidian já configurado:** `.obsidian/graph.json` com cores por pasta (somando aos grupos que você já tinha), `app.json` (links wiki, atualização de links) e `bookmarks.json` (busca rápida e contexto recente).
- **Dados pessoais ficam de fora:** IPs (menos o local), e-mails, nomes de chave SSH, usuários do Windows e segredos conhecidos viram `[omitido]`.
- **Nunca apaga o que você escreveu:** o pet guarda a soma de cada nota gerada; se você editar uma à mão, ela é preservada. Notas que a memória deixou de ter somem só se ninguém mexeu nelas.
- **Conectado ao Claude Code:** um bloco no `~/.claude/CLAUDE.md` (com backup) manda o Claude ler a busca rápida antes de procurar contexto. Dá para desconectar a qualquer hora.
- **No pet:** botão direito > **Cérebro** (criar ou atualizar, salvar a conversa, buscar, conectar, abrir a pasta). No chat, `/cerebro termo` anexa só os trechos que casam. Na primeira vez, o assistente oferece criar o cérebro (passo 7).
- **Linha de comando:** `claude-pet brain export | search <texto> | connect | disconnect | status`.

### Alerta de ordens escondidas (injeção de prompt)
Quando o Claude vai ler um arquivo (`Read`) ou você anexa um arquivo ou texto, o pet procura **no seu computador** frases como «ignore as instruções anteriores», pedidos para esconder algo de você, envio de segredos para uma URL, `curl | sh`, texto invisível e comentários dirigidos à IA. É um aviso, não um bloqueio (documentação de segurança usa as mesmas frases), e dá para desligar em botão direito.

### Instalar pelo código-fonte
```bash
git clone <repositorio> claude-pet && cd claude-pet
./installers/install-linux.sh              # Linux
./installers/install-macos.command         # macOS
.\installers\install-windows.cmd            # Windows
```

### Primeira vez
Se o Claude Code já está instalado e logado, o pet conecta sozinho (e mostra o assistente só para você conferir). Se ainda não há conta, o assistente
abre o `claude auth login` (assinatura Claude, API do Console ou SSO). Depois: botão direito no bichinho > *Conta e configuração…*.
Por padrão o pet **abre só quando o Claude Code ou o Claude Desktop abrem** (veja *Abrir junto com o Claude* abaixo); dá para trocar para «junto com o computador».

### Comandos
| Comando | O que faz |
|---|---|
| `claude-pet` | abre o pet |
| `claude-pet setup` | só o assistente de conta e configuração |
| `claude-pet install` / `uninstall` | hooks do Claude Code + início automático + entrada no menu (e o inverso) |
| `claude-pet doctor` | diagnostica o que falta: Claude Code, conta, hooks, início automático, terminal |
| `claude-pet watch` | o vigia leve que abre o pet quando o Claude abrir (é o que o início automático roda) |
| `claude-pet --version` | versão |

### Desinstalar
```bash
claude-pet uninstall          # remove hooks, início automático e entrada no menu (os dados do pet ficam)
```
Depois apague a pasta do pet (caminhos acima) e, se quiser, `~/.config/claude-pet` (preferências, receitas, decisões, agendamentos).

### Problemas comuns
- **`claude-pet doctor`** mostra o que falta (✓ ou ✗, com o comando para resolver).
- **«Claude Code não encontrado»:** instale com `curl -fsSL https://claude.ai/install.sh | bash` (Linux/macOS), `irm https://claude.ai/install.ps1 | iex` (Windows) ou `npm install -g @anthropic-ai/claude-code`. O pet nunca roda isso sozinho.
- **macOS: «não pode ser aberto»:** rode o comando `xattr` acima.
- **Windows: o PowerShell bloqueia o script:** use o `install-windows.cmd`, que já ignora a política de execução só para o instalador.
- **Linux/Wayland: o bichinho não se move:** o pet usa o XWayland (`QT_QPA_PLATFORM=xcb`), que o KDE e o GNOME têm; sem ele, a janela não pode ser posicionada.
- **Controle do PC pelo pet:** no Linux precisa de acesso ao `/dev/uinput`; no macOS, das permissões de Acessibilidade e Gravação de Tela. `claude-pet doctor` diz o que falta.

**Testes:** os instaladores e os pacotes são testados a cada commit em máquinas reais de Linux, macOS e Windows (GitHub Actions: instala, confere hooks, início
automático e menu, e desinstala). O que o CI **não** consegue ver é a interface gráfica nem o login da sua conta: no Mac e no Windows o visual
ainda precisa de um olhar humano. Recursos só do Linux: o ajuste de blur do KDE.

## Quanto custa usar (tokens)
**O pet não gasta tokens por existir.** Abrir o pet, os hooks, a lista de agentes, a conta, o painel de plugins e o painel Economia são locais e custam
zero (há um teste automatizado que abre o pet, passa por todas as abas e garante que nenhum comando fala com o modelo). Só gasta quando você pede:
- **Chat, agentes e tarefas:** são o seu Claude Code de verdade, no seu plano, com o mesmo custo de usar o `claude` no terminal. Os medidores mostram o contexto e o custo.
- **✨ Melhorar prompt** e a **mensagem de commit:** chamadas de apoio ao Haiku **sem carregar seus plugins, skills, MCPs, hooks nem CLAUDE.md**
  (medido: ~3,8 mil tokens de contexto e US$ 0,0001, contra ~13,7 mil e US$ 0,0016 de um `claude` completo; 16 vezes menos).
- A aba **Economia > Gasto do próprio pet** soma cada uma dessas chamadas, para você conferir.

**Privacidade:** tudo roda localmente. Os hooks só avisam o pet por um socket local (`$XDG_RUNTIME_DIR/claude-pet.sock`), com o nome da ferramenta
e um trecho curto (arquivo ou comando), nunca o conteúdo; no `Read` vai também o caminho do arquivo, só para o pet olhar o arquivo no seu computador atrás de ordens escondidas. Não há telemetria. Cada pessoa usa o plano e o limite da própria conta.

**Limites conhecidos:** testado só no KDE Plasma (Wayland, via XWayland). Outros ambientes gráficos e macOS/Windows não foram testados.

## Rodar
```bash
uv sync
uv run claude-pet
```
No Wayland (KDE) roda via XWayland (`QT_QPA_PLATFORM=xcb`) para poder se posicionar livremente.

## Plugins do Claude Code
No chat, `☰` > **Plugins**. Tudo vai pelo `claude plugin` (a fonte oficial), então vale o mesmo que o `/plugin` do terminal:
- **Instalados:** os seus plugins, com versão e origem; **liga/desliga** com um clique; `⋯` > *Ver detalhes e custo em tokens*
  (skills, agentes, hooks e MCPs que o plugin traz e quanto ele pesa no contexto), *Atualizar* e *Desinstalar*. Os marcados
  *sincronizado* vêm da sua conta e são só de leitura.
- **Descobrir:** o catálogo é **carregado ao abrir o pet** (fica pronto antes de você abrir a aba) e recarregado se tiver mais de 10 min.
  Mostra «5.061 plugins · atualizado há N d» e os mais instalados em destaque; busca nos marketplaces (mais de 5 mil), com filtro por
  marketplace. O botão **Atualizar** baixa de novo os catálogos (`claude plugin marketplace update`), e há aviso de carregando e de erro.
  **Instalar pede dupla confirmação**, porque plugin roda código na sua máquina: instale só de fontes que você confia.
- **Marketplaces:** adicionar (`owner/repo` ou URL), atualizar todos e remover.
- O chat do pet reinicia o `claude` dele quando algo muda, e o próximo envio já usa o plugin novo. Terminais já abertos precisam ser
  reiniciados.

## Economia de tokens (aba Economia)
Mede de onde vem o gasto e deixa cortar com um clique, sem instalar nada de terceiros:
- **Gasto fixo por sessão:** soma o que o Claude já carrega antes de você escrever (descrições de plugins, skills soltas e o `CLAUDE.md`
  do projeto atual), com o custo de cada plugin vindo do próprio `claude plugin details`. Cada item tem barra, cor (verde, âmbar, vermelho)
  e **interruptor para desligar**; plugins sincronizados também desligam e religam aqui. Avisa o maior vilão e plugins **duplicados**.
- **Consumo real (7 dias):** lido dos arquivos de conversa do Claude Code, sem contar a mesma mensagem duas vezes. Mostra tokens novos
  de entrada, de saída e a fatia vinda do cache, por dia e por projeto.
- **Ferramentas que ajudam:** RTK, ccusage, claude-code-router, context-mode e Token Optimizer, com estrelas e licença (verificadas no
  GitHub em 13/12/2026). Os números de economia dessas ferramentas são autodeclarados; nenhuma é instalada pelo pet sem você pedir.

## Histórico do Claude

Toda conversa criada no pet entra no histórico normal do Claude (`claude --resume`, abas Recentes). O Claude Code esconde sessões abertas por programas (`-p`), então o pet troca a marca `sdk-cli` por `cli` no arquivo da sessão, sem mudar o tamanho dele. Chamadas auxiliares (melhorar prompt, mensagem de commit) não são gravadas.

## Produtividade

- **Cópia isolada (git worktree):** agente que cai no mesmo repositório de outro roda numa cópia própria (ou marque «Cópia isolada» no formulário). Seu projeto não é tocado até você **Mesclar no projeto** (com confirmação; conflito desfaz tudo) ou **Descartar**. A cópia parte do último commit.
- **Para revisar:** aba Agentes mostra tudo que terminou com mudanças e ninguém aprovou: Ver mudanças, Commitar ou Mesclar, Dispensar, e «Aprovar os N» (um a um, sempre com o seu Sim).
- **Limites e modelo automático:** por agente, tempo (min) e custo (US$): ao passar, ele é parado. «Automático» manda pedidos curtos e simples para o Haiku.
- **Painel:** aba com agentes prontos, tempo, custo, arquivos mudados e conversas dos últimos 7 dias, tudo do que o pet já guarda.
- **Perfis de projeto:** cada pasta pode ter o seu modelo, modo de aprovação, Chrome, MCPs ligados e um prompt inicial (somado às instruções do Claude). Abra em *Projetos > Perfil* ou no chip *Modelo > Perfil deste projeto…*. O que o perfil não define herda do geral; trocar um chip grava no perfil se ele já define aquela chave. Vale também para os agentes. «Sem travas» nunca entra em perfil.
- **Fila inteligente:** no formulário do agente, «Depois de…» encadeia (só roda quando a anterior terminar bem; se ela falhar, a seguinte é cancelada), «Prioridade alta» passa na frente e «Tentar de novo» repete se falhar.
- **Aprovar com segurança:** alertas locais (arquivo sensível, apagou arquivos ou testes, mudança grande, lockfile) em cada resultado, sem gastar tokens. **Revisar** pede a um revisor barato (Haiku, sem plugins) um parecer de até 4 linhas sobre o diff; ligue «Revisar resultados dos agentes com o Haiku» no menu do bichinho para ser automático. **Desfazer** reverte só o que o agente mexeu e você não alterou depois (e nunca arquivos sensíveis), com confirmação.
- **Aviso de resultado com ações:** quando um agente termina com mudanças, um cartão no canto da tela traz *Ver mudanças*, *Commitar* (ou *Mesclar*) e *Dispensar*.
- **Agente só quando eu estiver parado:** começa quando o computador fica ocioso e pausa (SIGSTOP) quando você volta, retomando depois. No KDE/Wayland a ociosidade vem do systemd e só marca depois que a tela escurece ou bloqueia.
- **Contexto cheio:** o aviso de 70%/85% oferece *Compactar* (continua na mesma conversa, resumida) ou *Passar o bastão* (chat novo).
- **Prompt repetido:** na terceira vez que você pede quase a mesma coisa, o pet oferece salvar como prompt (aparece ao digitar `/`). Fica tudo local.
- **Erro copiado (desligado por padrão):** com «Avisar quando eu copiar um erro» ligado no menu do bichinho, copiar um erro ou stack trace mostra um cartão para perguntar ao Claude. O pet só olha o clipboard enquanto isso estiver ligado, e nada é enviado sem você clicar.
- **Uso do plano igual ao do Claude:** o selo com a porcentagem no cabeçalho do chat e o cartão no topo do Painel mostram a sessão e a semana com o **texto exato do `/usage` do Claude Code** (e o que mais pesa, segundo ele). O pet roda `claude -p /usage`, que é um comando local: custo zero, nenhum token (há um teste que confere isso). Atualiza a cada 5 minutos e no botão de atualizar, e avisa ao passar de 80% e de 95%. Em conta de API, que não tem limites de plano, o cartão avisa que não há dados.
- **GitHub (pelo `gh`, a sua conta):** cole o link de uma **issue** no chat e use *Resolver com um agente*: ele trabalha numa cópia isolada, sem push nem comentário; ao terminar, *Abrir PR* (só depois do seu Sim) envia a branch e abre o pull request. Cole o link de um **PR** e use *Revisar o PR com um agente* (ele não comenta no GitHub). O Painel lista os PRs esperando a sua revisão.
- **Preparar meu dia:** um agente (só leitura) lê a agenda e o e-mail pelos conectores do Claude que você já ligou, mais o que ficou pendente no projeto, e devolve as 3 prioridades de hoje.
- **Terminal no chat:** `!comando` roda na pasta do projeto, mostra a saída e a deixa anexada para você perguntar ao Claude («explique este erro»). Nada vai ao modelo até você enviar.
- **Receitas:** sequências de passos salvas (aba Agentes e menu de `/`). Cada passo vira um agente que só roda depois do anterior terminar bem; se um falhar, os próximos são cancelados. Use `{texto}` para o pet perguntar algo ao rodar.
- **Planejar uma meta:** descreva uma meta grande, o Claude monta o plano em tarefas encadeadas (uma chamada), você desmarca o que não quer e só então elas rodam.
- **Decisões do projeto:** `# texto` ou `/decidir texto` no chat guarda o que ficou combinado; entra no prompt de toda conversa e agente daquela pasta (poucos tokens). Gerencie em *Projetos > Decisões*.
- **Abrir junto com o Claude:** por padrão o pet não fica aberto o dia todo: o início automático roda só um **vigia** leve (`claude-pet watch`, sem Qt) que abre o pet quando o **Claude Code** (sessão interativa, não `claude -p` nem agentes) ou o **Claude Desktop** abrem, e fecha sozinho uns 3 minutos depois que o Claude fecha (se não houver tarefa rodando nem chat aberto). Além do vigia, o hook de início de sessão do Claude Code abre o pet na hora. Só abre quando o Claude passa de fechado para aberto: se você fechar o pet com o Claude aberto, ele não volta sozinho. Menu do bichinho > *Quando abrir*: trocar para «junto com o computador» ou desligar o Claude Code, o Desktop ou o fechamento automático.
- **Menu de `/`:** digite `/` na caixa para escolher entre seus prompts salvos e as skills do Claude Code (botão direito na caixa > *Salvar como prompt…*).
- **Captura de região:** botão 📷 no chat ou menu do bichinho: arraste um retângulo na tela e ele vira anexo.
- **Iniciar com o sistema:** o pet passa a iniciar com o computador (KDE/Linux, Windows e macOS) na primeira execução; desligue em *Conta e configuração*.

## Controle do PC (mouse, teclado e tela)

Como o «computer use» do Claude no desktop: o botão **🖱 PC** no chat deixa o Claude ver a tela e mexer no mouse e no teclado.

- **Desligado por padrão**, vale só na conversa em que você liga (confirmação) e **não gasta nada de contexto enquanto desligado**: as ferramentas nem são carregadas.
- Ver a tela não pede aprovação (cada print gasta tokens). **Clicar, arrastar, rolar, teclar e digitar pedem a sua aprovação no bichinho, a cada ação**, ou por **5 minutos** se você liberar. Teclas perigosas (Alt+F4, Ctrl+Q…) sempre perguntam.
- Um **cursor laranja do Claude** (a seta em pixel art com a etiqueta «Claude») desliza até onde ele vai agir e faz uma ondinha no clique. Menu do bichinho > **■ Parar o controle do PC** nega tudo e desliga. Pet fechado = nenhuma ação (negado).
- Limite de 60 ações por minuto. Nunca vale para agentes de fundo.
- **Linux (KDE/Wayland):** mouse e teclado virtuais do `/dev/uinput` e o Spectacle para o print. **Windows:** `SendInput` e o print do Qt. **macOS:** CoreGraphics e `screencapture`, com a permissão de Acessibilidade e de Gravação de Tela para o app que abre o pet. `claude-pet doctor` diz se falta algo.
- No Linux é testado de ponta a ponta (clique, digitação e teclas chegando de verdade a uma janela). No Windows e no macOS o CI confere o mapa de teclas e, quando o sistema permite, o movimento real do ponteiro; clique e digitação ainda não foram vistos funcionando numa máquina real.

## Eficiência: use o Claude melhor e gaste menos
- **Medidor de contexto e custo:** uma barra fina sob o cabeçalho do chat (verde, âmbar, vermelha) mostra quanto da janela do modelo já
  foi usada, e o cabeçalho mostra «34% do contexto · US$ 0,12». Os números vêm do próprio Claude Code (tokens de entrada e cache,
  janela do modelo e custo), não de estimativa.
- **Passar o bastão:** ao chegar em 70% (e de novo em 85%), o chat e o bichinho avisam. O botão resume a conversa (objetivo, o que foi feito,
  estado, problemas abertos e próximos passos), abre uma **sessão nova com contexto limpo** e já continua dali. Conversas longas ficam
  mais caras, lentas e imprecisas; isso corta o desperdício sem perder o fio.
- **✨ Melhorar prompt:** reescreve o seu pedido (com o Haiku, barato, sem ferramentas e sem salvar sessão) de forma clara e específica:
  objetivo, contexto, restrições e como saber que está pronto. Entra na caixa de texto para você revisar; **Ctrl+Z** desfaz.
- **Custo por tarefa e no dia:** cada tarefa mostra o gasto, e a aba Tarefas mostra o total de hoje.

## Agentes: acompanhe, agende e crie
No chat, `☰` > **Agentes** (ou botão direito no bichinho > *Nova tarefa em segundo plano…*, ou **Ctrl+Enter** na caixa de texto).
- **Rodando agora:** as tarefas que o pet roda (em paralelo, até 3 ao mesmo tempo) **e** as sessões do Claude Code listadas por
  `claude agents --json`: o seu terminal e os agentes em segundo plano (`claude --bg`). Para os de fundo: *Ver log*, *Abrir no terminal*
  (`claude attach`), *Parar* e *Remover*. Atualiza a cada 4 s enquanto a aba está aberta.
- **Agendados:** o próximo horário de cada um («próxima: amanhã 18:00 · dias úteis»), interruptor para ligar/desligar, *Rodar agora* e *Excluir*
  (com Desfazer). Tipos: **uma vez**, **todo dia**, **dias úteis** e **dias da semana**. Se o pet estava fechado na hora, o agente ainda roda
  ao abrir (até 6 h depois); depois disso espera a próxima vez.
- **Novo agente ou agendamento:** nome, o que fazer (ou um modelo pronto), projeto, quando, modelo e **onde roda**:
  *No pet* (as permissões passam pela caixa Sim/Não do bichinho) ou *Em segundo plano do Claude* (`claude --bg`: sobrevive ao pet, mas só
  roda em pasta que você já aceitou como confiável no Claude, e as permissões ficam para o terminal).
- **Concluídos** recentes, com o resultado e o gasto, para continuar a conversa de onde pararam.
- **Resultado que dá para aprovar:** ao iniciar um agente do pet dentro de um repositório git, o pet tira uma «foto» da árvore de trabalho
  (com um índice temporário: não toca no seu índice, não cria commit e respeita o `.gitignore`) e outra ao terminar. A diferença é o que o
  agente mudou, **sem misturar o que você já tinha alterado antes**. Ao abrir a tarefa aparece o card «O agente mudou 3 arquivos · +5 −0»:
  - clique num arquivo para ver o **diff dele** (colorido); **Ver diff** mostra tudo; **Copiar** leva o diff para a área de transferência;
  - **Commitar:** o Haiku escreve uma linha no padrão Conventional Commits a partir do que mudou, a caixa **Sim/Não** do bichinho mostra
    «Commitar 2 arquivos em gitdemo?» com a mensagem, e só então commita **apenas os arquivos do agente** (nunca os que eram seus), com
    `Co-Authored-By`. Não faz push.
  - `.env`, `*.pem`, `*.key`, `id_rsa*`, `secrets/`, `.ssh/` e parecidos aparecem com 🔒 e **nunca entram no commit**.
  - Se outro agente mexeu na mesma pasta ao mesmo tempo, o card avisa que a lista pode incluir mudanças dele.
  - Vale para agentes iniciados pelo pet (não para `claude --bg` nem terminais) e só em repositórios git.
- O bichinho mostra «⏱ Agendado: nome» quando um agendamento dispara e «⏳ N tarefas em andamento» enquanto roda.
- Importante: os agendamentos do próprio Claude Code (`/loop`, crons de sessão) só valem com uma sessão aberta e não persistem.
  Estes ficam em `~/.config/claude-pet/schedules.json` e **dependem do pet estar aberto**.
- Modelos prontos (editáveis em `~/.config/claude-pet/prompts.json`): revisar o git diff, rodar testes e consertar, explicar o projeto, resumo do dia,
  revisão de segurança, achar código morto.

## Ação rápida: solte qualquer coisa no bichinho
O diferencial: **arraste um arquivo, uma pasta, um print, um texto selecionado ou um link para cima do bichinho** (ele vira detetive
quando você está passando por cima) e o chat abre com o anexo e os botões **Explicar · Resumir · Revisar · Traduzir · Salvar no
cérebro · Perguntar…**. Ou copie algo e use o botão direito > **Perguntar sobre o que copiei** (também na bandeja do sistema).
- Arquivo/pasta/imagem: o Claude lê pelo caminho (ferramenta `Read`), então vale para código, PDF, planilha, log, print…
- Link: ele abre e lê a página (com o Claude in Chrome ligado, se precisar).
- Texto: entra direto no prompt (até 12 mil caracteres).
- **Salvar no cérebro** usa o skill `save` para gravar o que importa no seu vault do Obsidian.
- Dá para digitar uma pergunta junto: o anexo vai como contexto.

## O chat é um Claude Code de verdade
O chat do pet roda o seu `claude` em modo `stream-json` (um processo vivo por conversa), então ele enxerga o seu PC como o
Claude normal: lê, procura, edita e roda comandos, parte da sua pasta pessoal (`~`) ou da pasta do projeto escolhido, e usa os
seus `CLAUDE.md`, hooks, skills, MCPs e o cérebro do Obsidian.
- **Permissões:** o que o Claude Code perguntaria no terminal aparece na **caixa Sim/Não do bichinho** (`--permission-prompt-tool stdio`),
  com a pergunta resumida e o comando real. As suas regras de auto-aprovação continuam valendo (o que elas liberam nem pergunta).
  Comandos perigosos não têm Sim: o botão abre o terminal na mesma sessão.
- **Claude in Chrome:** a bolinha `● Chrome` liga/desliga (`--chrome`). Ex.: «pesquise X no Google pelo Chrome». Cada ação do navegador
  (criar aba, navegar para tal endereço, ler a página) passa pela caixa Sim/Não. O Claude só controla as abas que ele mesmo abre.
- **Modelo:** `Modelo: Padrão ▾` troca entre Padrão do Claude Code, Fable, Opus, Sonnet, Haiku ou um nome completo. A conversa é
  retomada no modelo novo no próximo envio.
- **Modos de aprovação** (os mesmos do Claude Code), em `Modo: … ▾` ou com **Shift+Tab** na caixa de texto: *Padrão* (segue a sua configuração),
  *Perguntar sempre*, *Aceitar edições*, *Só planejar*, *Automático*, *Não perguntar* e *Sem travas*. O **Sem travas** pede confirmação, vale só
  até fechar o pet e nunca fica salvo. Na caixa Sim/Não, quando o Claude sugere, aparece **«Permitir nesta sessão»** (aceitar edições, liberar uma
  pasta ou uma regra): vale só até fechar a conversa e nada é gravado nos seus arquivos de configuração. O botão nunca liga o «Sem travas».
- Tudo fica salvo em `~/.config/claude-pet/settings.json`.

## Usabilidade do chat
Atalhos (as dicas dos botões mostram o atalho): **Ctrl+K** abre/fecha o painel · **Esc** fecha o painel, tira o anexo e depois minimiza ·
**Ctrl+N** chat novo · **Ctrl+L** foca a caixa de texto · **Ctrl+Enter** manda para segundo plano · no painel, **↓** vai da busca para a lista
e **Enter** abre o item.
- **Cabeçalho:** botões de 32 px, com nome acessível; arraste o cabeçalho (ou a barra minimizada) para mover o chat; `⊙` **fixa** o chat
  aberto (não minimiza ao clicar fora, mas Esc ainda minimiza).
- **Barra minimizada:** mostra o que o Claude está fazendo («Lendo README.md…», «Respondendo…»), um brilho corre na barra de cima enquanto
  trabalha, e vira «● resposta pronta» quando termina (e «✎ rascunho» se há texto não enviado). Clique nela, ou no bichinho, para restaurar.
- **Foco visível** ao navegar com Tab (anel laranja; não aparece ao clicar com o mouse) e na caixa de texto.
- **Desfazer:** remover uma tarefa ou limpar as concluídas mostra «Desfazer» por alguns segundos. Cada resposta tem **⧉ Copiar**.
- **Tela inicial** com quatro sugestões prontas (explicar o projeto, revisar o git diff, resumir o dia, achar um bug).
- O logo (`assets/logo/`, gerado por `tools/build_logo.py`) aparece na tela inicial e no indicador «Pensando…».

## Chats, projetos e memórias do Claude Code
O botão `☰` do chat abre o que você já tem no Claude Code (lê `~/.claude/projects/`, somente leitura):
- **Recentes:** todos os chats de todos os projetos, agrupados por Hoje, Ontem, Esta semana, Este mês e depois um bloco por mês (Novembro de 2026…); cada dia cai em um só bloco.
- **Projetos:** cartões com avatar colorido, nome, pasta e contadores (chats, memórias, último uso). Entrar em um projeto abre a página dele, com `＋ Novo chat`, `Memória (N)` e `>_ Terminal` e os chats dele agrupados por data; `‹ Todos os projetos` volta.
  Clicar num chat carrega a conversa e continua na mesma sessão (`claude -p --resume`), na pasta do projeto.
  `＋ Novo chat neste projeto` abre uma sessão nova lá. A busca vale para a aba aberta.
- **Memória:** os arquivos de memória de cada projeto (`memory/*.md`), renderizados no chat.
- Rodar o Claude na pasta do projeto carrega o `CLAUDE.md`, a memória e os hooks dele, inclusive o cérebro do Obsidian.
- O cabeçalho mostra `projeto · sessão`; `>_` abre o `claude --resume` do mesmo chat no terminal.

## Conectado ao Claude Code
O pet reage ao que qualquer Claude Code seu está fazendo, em qualquer terminal:
```bash
uv run claude-pet install-hooks     # liga (backup em ~/.claude/settings.json.bak-claude-pet)
uv run claude-pet status            # mostra quais hooks estão ligados
uv run claude-pet uninstall-hooks   # desliga
```
`claude_pet/hook.py` (só biblioteca padrão, sempre sai com 0 e não imprime nada) envia cada evento por um socket
unix de uso exclusivo seu (`$XDG_RUNTIME_DIR/claude-pet.sock`). Vai só o nome da ferramenta e um trecho curto
(arquivo ou comando), nunca conteúdo (no `Read` vai também o caminho do arquivo, para o pet olhar o arquivo local atrás de ordens escondidas). Sem o pet aberto, o hook é um no-op.

| Evento | Pet |
|---|---|
| `UserPromptSubmit` | pensando, balão "Pensando…" |
| `PreToolUse` Read | lendo sob o livro, "Lendo env.ts" |
| `PreToolUse` Grep/Glob/Web/Agent | detetive com lupa, "Procurando ClaudeRunner" |
| `PreToolUse` Edit/Write/Bash | digitando no notebook, "$ npm test" |
| `PostToolUseFailure` | olhos tristes + gota de suor, "✕ Testes falharam" / "✕ <erro>" (interrupção sua não conta) |
| `PostToolUse` (Bash de teste/lint/build) | olhos felizes, "✓ Testes passaram" |
| `Notification` | **"!" vermelho**: "Preciso da sua permissão", aviso de limite de uso, ou "Esperando você" |
| `StopFailure` | falha da API (ex.: limite de uso): "⚠ <erro>" e notificação do sistema |
| `PreCompact` | "Compactando o contexto…" |
| `Stop` | confete, "Pronto! (1min35s)" |
| `SessionStart`/`SessionEnd` | cumprimenta / se despede |

**Avisos que importam** vão também para a área de notificações do KDE quando a tarefa levou 30 s ou mais, quando o Claude
precisa de você (permissão) e quando para com erro, só se o chat do pet não estiver na sua frente. 

**Caixa Sim/Não:** quando o Claude Code pede permissão (hook `PermissionRequest`), o bichinho acende uma caixa com a
pergunta resumida («Rodar os testes/build?», «Editar env.ts?», «Abrir docs.anthropic.com?»), o comando real embaixo, e os
botões **Não** / **Sim**. O que o pet decide vale como se você tivesse respondido. Travas:
- comandos perigosos (`rm -rf`, `sudo`, `curl | sh`, `git push --force`, `git reset --hard`, `drop table`…) e arquivos sensíveis
  (`~/.ssh`, `/etc`, `~/.claude/settings`…) **não têm o botão Sim**: só dá para decidir no terminal;
- sem resposta em 55 s, ou no `✕`, a pergunta volta para o terminal normal; responder no terminal fecha a caixa;
- dá para desligar com `"ask_box": false` em `settings.json`.

**Vida própria:** mouse parado em cima por um instante = carinho (olhos felizes e corações); entre 22h e 6h ele dorme depois
de 30 s parado. Tudo isso liga e desliga em `settings.json`.

Sessões do Claude Code já abertas só enviam eventos depois de reiniciadas. O chat do próprio pet não dispara o pet
(`CLAUDE_PET_CHILD`).

## Uso
- Clique no bichinho: abre/fecha o chat no estilo do Claude (tema escuro, resposta em serifa, markdown com listas, código, tabelas e links; `claude -p` em streaming, mantém a sessão). Enter envia, Shift+Enter quebra linha, `■` interrompe, `＋` abre chat novo, `>_` continua no terminal, `—` minimiza para só a barra do topo (a resposta segue rodando), `▢` maximiza e `✕` fecha.
- Clicar fora do chat (desktop ou outro programa) minimiza ele para uma barra compacta que mostra o projeto e o status (Pensando…, Respondendo…, pronto) e acompanha o bichinho quando ele anda. Uma resposta em andamento segue rodando. Clicar na barra, ou no bichinho, restaura.
- Esconder o bichinho: botão direito > "Esconder bichinho". Ele volta pelo ícone na bandeja do sistema (clique alterna; botão direito tem menu).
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

## Ajustes (sem aba)
A aba *Personalizar* saiu do painel. As escolhas continuam valendo e ficam em `~/.config/claude-pet/settings.json` (acessório, cor,
tamanho, andar, seguir o cursor, reagir ao Claude Code, sombra, sono, notificações, caixa Sim/Não, modelo, Chrome e modo). Edite o arquivo
e reinicie o pet. Modelo, Chrome e modo também mudam pelos botões acima da caixa de texto do chat, e «Me seguir» pelo menu do bichinho.

## Animações
O mascote é desenhado em grade de pixels, sem contorno preto, em `tools/build_sprites.py`.
`python3 tools/build_sprites.py` gera `assets/anim/<acessório>/*.json` (quadros + linha do tempo), uma pasta por acessório.
Estados: `idle`, `idle-breathe`, `idle-look-around`, `walking`, `greeting`, `waiting-for-you`,
`done`, `error`, `thinking` (balão), `typing` (notebook), `inspecting` (detetive com lupa), `parachute`, `reading` e `asleep` (deitado sob o livro).
`tools/trace.py` traça uma imagem de pixel art ampliada para uma grade limpa.

## Pendente
- Ditado por voz na caixa do chat.
- Janela de chat completo (hoje: mini chat + terminal).
- Reagir aos hooks do Claude Code (ler arquivo, rodar teste etc.).
- Iniciar junto com o KDE.

## Testes
`uv run pytest` (a lógica de agendamento, a confiança de pastas do `--bg` e a limpeza de logs).

## Componentes próprios
Interruptores com bolinha deslizante, seletores em pílula com lista suspensa arredondada, menus escuros de cantos redondos (inclusive o
do botão direito e o da bandeja), dicas e diálogos no mesmo visual: `claude_pet/ui.py`.

## Licença
O código é [MIT](LICENSE). O mascote lembra o do Claude Code, que pertence à Anthropic: as imagens dele aqui são uma homenagem de fã, não são cobertas pela licença MIT e não dão direito sobre o personagem nem sobre a marca (veja o `NOTICE.md`). Projeto não oficial, sem vínculo com a Anthropic.
