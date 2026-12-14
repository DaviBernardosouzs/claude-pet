#!/usr/bin/env bash
# Instalador do claude-pet para Linux e macOS (chamado por install-linux.sh e install-macos.command).
# Instala numa pasta propria (nao mexe no Python do sistema), conecta ao Claude Code da pessoa, liga "iniciar com o computador" e abre o pet.
#   -y / --yes       nao pergunta nada (aceita instalar o que faltar)
#   --no-claude      nao oferece instalar o Claude Code
#   --no-launch      nao abre o pet no fim
set -euo pipefail
YES=0; NO_CLAUDE=0; NO_LAUNCH=0
for a in "$@"; do case "$a" in -y|--yes) YES=1;; --no-claude) NO_CLAUDE=1;; --no-launch) NO_LAUNCH=1;; esac; done
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$(cd "$HERE/.." && pwd)"
# Pacote de release: o .whl esta ao lado deste script e e instalado no lugar do codigo-fonte. Na pasta do repositorio nao ha .whl: instala do fonte.
WHEEL="$(ls "$HERE"/claude_pet-*.whl 2>/dev/null | head -1 || true)"
TARGET="${WHEEL:-$SRC}"
OS="$(uname -s)"
if [ "$OS" = "Darwin" ]; then HOME_DATA="$HOME/Library/Application Support/claude-pet"; else HOME_DATA="${XDG_DATA_HOME:-$HOME/.local/share}/claude-pet"; fi
VENV="$HOME_DATA/venv"; BIN="$HOME/.local/bin"
export PATH="$BIN:$HOME/.claude/local:$PATH"
say() { printf '\n==> %s\n' "$*"; }
ask() { [ "$YES" = 1 ] && return 0; read -r -p "$1 [S/n] " r </dev/tty || return 1; [[ -z "$r" || "$r" =~ ^[sSyY] ]]; }

say "claude-pet: instalando para $([ "$OS" = Darwin ] && echo macOS || echo Linux)"

# 1) Python 3.11+ (o instalador cria uma pasta propria, nao altera o Python do sistema)
PY=""
for c in python3.13 python3.12 python3.11 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then PY="$(command -v "$c")"; break; fi
done
if [ -z "$PY" ]; then
  echo "Nao encontrei o Python 3.11 ou mais novo."
  if ask "Baixar o 'uv' (gerenciador oficial da Astral, instala o Python sozinho) e usar?"; then
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
    uv python install 3.12
    PY="$(uv python find 3.12)"
  else
    if [ "$OS" = Darwin ]; then echo "Instale com: brew install python@3.12  (ou python.org) e rode de novo."; else echo "Instale o python3 (3.11+) pelo gerenciador de pacotes da sua distro e rode de novo."; fi
    exit 1
  fi
fi
echo "Python: $PY ($("$PY" -c 'import sys; print(sys.version.split()[0])'))"

# 2) pet numa pasta propria
say "Instalando o claude-pet em $HOME_DATA"
mkdir -p "$HOME_DATA" "$BIN"
"$PY" -m venv "$VENV"
"$VENV/bin/python" -m pip install --quiet --upgrade pip
echo "Instalando a partir de: $TARGET"
"$VENV/bin/python" -m pip install --quiet --upgrade "$TARGET"
ln -sf "$VENV/bin/claude-pet" "$BIN/claude-pet"

# 3) Claude Code
if ! command -v claude >/dev/null 2>&1; then
  echo "O Claude Code nao esta instalado."
  if [ "$NO_CLAUDE" = 0 ] && ask "Instalar o Claude Code agora (instalador oficial: claude.ai/install.sh)?"; then
    curl -fsSL https://claude.ai/install.sh | bash
    export PATH="$BIN:$HOME/.claude/local:$PATH"
  else
    echo "Sem o Claude Code o pet abre, mas o chat so funciona depois de instalar (veja: claude-pet doctor)."
  fi
fi

# 4) conecta: hooks no Claude Code, iniciar com o computador e entrada no menu
say "Conectando ao seu Claude Code"
"$VENV/bin/claude-pet" install
say "Diagnostico"
"$VENV/bin/claude-pet" doctor || true

if command -v claude >/dev/null 2>&1 && ! claude auth status >/dev/null 2>&1; then
  echo
  echo "Voce ainda nao entrou na sua conta: o pet abre um assistente e faz o login (ou rode: claude auth login)."
fi

if [ "$NO_LAUNCH" = 0 ]; then
  say "Abrindo o pet"
  nohup "$VENV/bin/claude-pet" >/dev/null 2>&1 &
fi
say "Pronto. Para desinstalar: claude-pet uninstall"
