#!/usr/bin/env bash
set -euo pipefail
command -v python3 >/dev/null || { echo 'Install Python 3 first.'; exit 1; }
source_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
mkdir -p "$HOME/.local/bin"
install -m 755 "$source_dir/shivamnex.py" "$HOME/.local/bin/shivamnex"
printf 'Installed: %s\n' "$HOME/.local/bin/shivamnex"
printf 'Run: export PATH="$HOME/.local/bin:$PATH"\nThen: shivamnex\n'
