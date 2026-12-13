#!/usr/bin/env bash
# Instalador do claude-pet para Linux. Uso: ./installers/install-linux.sh [-y] [--no-claude] [--no-launch]
exec bash "$(dirname "${BASH_SOURCE[0]}")/install-unix.sh" "$@"
