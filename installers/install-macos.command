#!/usr/bin/env bash
# Instalador do claude-pet para macOS. De dois cliques neste arquivo, ou rode no Terminal: ./installers/install-macos.command
# Se o macOS bloquear por vir da internet: xattr -d com.apple.quarantine installers/install-macos.command
cd "$(dirname "$0")"
bash ./install-unix.sh "$@"
status=$?
if [ -t 0 ] && [ -z "${CI:-}" ]; then echo; read -r -p "Pressione Enter para fechar…" _ ; fi
exit $status
