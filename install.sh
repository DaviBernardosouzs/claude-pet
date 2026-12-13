#!/usr/bin/env bash
# Instala o claude-pet a partir desta pasta e conecta ao seu Claude Code. Nao baixa nada de terceiros alem das dependencias do pacote.
set -euo pipefail
cd "$(dirname "$0")"
if ! command -v claude >/dev/null 2>&1; then
  echo "Aviso: nao encontrei o Claude Code. Instale depois (https://claude.ai/install.sh ou npm i -g @anthropic-ai/claude-code); o claude-pet setup ajuda."
fi
if command -v uv >/dev/null 2>&1; then uv tool install --force .
elif command -v pipx >/dev/null 2>&1; then pipx install --force .
else python3 -m pip install --user --upgrade . ; export PATH="$HOME/.local/bin:$PATH"; fi
claude-pet install
echo "Pronto. Abrindo o pet (na primeira vez ele mostra o assistente de conta)…"
nohup claude-pet >/dev/null 2>&1 &
