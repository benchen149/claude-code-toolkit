#!/usr/bin/env bash
# Install git-platform-mcp on this machine.
# Missing prerequisites are only reported with install commands; nothing is
# installed with sudo here. Login (gh auth login) is interactive: run it yourself.
set -u

src="${BASH_SOURCE[0]}"
if [[ $src == */* ]]; then dir="${src%/*}"; else dir="."; fi
DIR="$(cd "$dir" && pwd)"

missing=0
need() { # <command> <how to install>
  if ! command -v "$1" >/dev/null 2>&1; then
    printf 'missing: %s\n  %s\n' "$1" "$2"
    missing=1
  fi
}

need git    "sudo apt install git"
need gh     "install the GitHub CLI: https://github.com/cli/cli/blob/trunk/docs/install_linux.md (apt route: see /setup-github-ssh Step 2 in this toolkit)"
need pipx   "sudo apt install pipx && pipx ensurepath"
need claude "install Claude Code: https://claude.com/claude-code"

if [ "$missing" -ne 0 ]; then
  printf '\nInstall the items above, then run this script again.\n'
  exit 1
fi

pipx install --force "$DIR" || exit 1

if claude mcp get git-platform >/dev/null 2>&1; then
  printf 'MCP server git-platform is already registered.\n'
else
  claude mcp add --scope user git-platform -- git-platform-mcp || exit 1
fi

printf '\nLogin is interactive. If gh is not logged in yet, type this in Claude Code:\n  ! gh auth login\n\n'
git-platform-mcp doctor
