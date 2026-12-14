#!/usr/bin/env bash
# Instalador do pacote autonomo do claude-pet (Linux e macOS): NAO precisa de Python. Copia o app para uma pasta propria,
# conecta ao Claude Code, liga "iniciar com o computador" e abre o pet.
#   -y / --yes       nao pergunta nada
#   --no-claude      nao oferece instalar o Claude Code
#   --no-launch      nao abre o pet no fim
set -euo pipefail
YES=0; NO_CLAUDE=0; NO_LAUNCH=0
for a in "$@"; do case "$a" in -y|--yes) YES=1;; --no-claude) NO_CLAUDE=1;; --no-launch) NO_LAUNCH=1;; esac; done
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OS="$(uname -s)"
if [ "$OS" = "Darwin" ]; then DATA="$HOME/Library/Application Support/claude-pet"; else DATA="${XDG_DATA_HOME:-$HOME/.local/share}/claude-pet"; fi
APP="$DATA/app"; BIN="$HOME/.local/bin"
export PATH="$BIN:$HOME/.claude/local:$PATH"
say() { printf '\n==> %s\n' "$*"; }
ask() { [ "$YES" = 1 ] && return 0; read -r -p "$1 [S/n] " r </dev/tty || return 1; [[ -z "$r" || "$r" =~ ^[sSyY] ]]; }

[ -x "$HERE/claude-pet/claude-pet" ] || { echo "Nao encontrei a pasta claude-pet ao lado deste instalador."; exit 1; }
say "claude-pet: instalando para $([ "$OS" = Darwin ] && echo macOS || echo Linux)"

say "Copiando o app para $APP"
mkdir -p "$DATA" "$BIN"
if [ -d "$APP" ]; then "$APP/claude-pet" uninstall-hooks >/dev/null 2>&1 || true; pkill -f "$APP/claude-pet" 2>/dev/null || true; fi
rm -rf "$APP"
cp -R "$HERE/claude-pet" "$APP"
chmod +x "$APP/claude-pet" "$APP/claude-pet-hook"
[ "$OS" = Darwin ] && xattr -dr com.apple.quarantine "$APP" 2>/dev/null || true
ln -sf "$APP/claude-pet" "$BIN/claude-pet"

if ! command -v claude >/dev/null 2>&1; then
  echo "O Claude Code nao esta instalado."
  if [ "$NO_CLAUDE" = 0 ] && ask "Instalar o Claude Code agora (instalador oficial: claude.ai/install.sh)?"; then
    curl -fsSL https://claude.ai/install.sh | bash
    export PATH="$BIN:$HOME/.claude/local:$PATH"
  else
    echo "Sem o Claude Code o pet abre, mas o chat so funciona depois de instalar (veja: claude-pet doctor)."
  fi
fi

say "Conectando ao seu Claude Code"
"$APP/claude-pet" install
say "Diagnostico"
"$APP/claude-pet" doctor || true

if command -v claude >/dev/null 2>&1 && ! claude auth status >/dev/null 2>&1; then
  echo; echo "Voce ainda nao entrou na sua conta: o pet abre um assistente e faz o login (ou rode: claude auth login)."
fi
if [ "$NO_LAUNCH" = 0 ]; then
  say "Abrindo o pet"
  nohup "$APP/claude-pet" >/dev/null 2>&1 &
fi
say "Pronto. Para desinstalar: claude-pet uninstall"
