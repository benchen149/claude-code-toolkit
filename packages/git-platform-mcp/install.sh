#!/usr/bin/env bash
# Install git-platform-mcp on this machine.
# Missing prerequisites are only reported with install commands; nothing is
# installed with sudo here. Logins (gh / glab auth login) are interactive: run them yourself.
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

GH_HINT="install the GitHub CLI: https://github.com/cli/cli/blob/trunk/docs/install_linux.md (apt route: see /setup-github-ssh Step 2 in this toolkit)"
GLAB_HINT="install glab from the official .deb (verify checksums.txt), NOT the snap: https://gitlab.com/gitlab-org/cli/-/releases"

have() { command -v "$1" >/dev/null 2>&1; }

need git    "sudo apt install git"
need pipx   "sudo apt install pipx && pipx ensurepath"
need claude "install Claude Code: https://claude.com/claude-code"

# one platform CLI is enough
if ! have gh && ! have glab; then
  need gh   "$GH_HINT"
  need glab "$GLAB_HINT"
  printf '(at least one of gh / glab is required)\n'
elif ! have gh; then
  printf 'optional: gh (only needed for GitHub repos)\n  %s\n' "$GH_HINT"
elif ! have glab; then
  printf 'optional: glab (only needed for GitLab repos)\n  %s\n' "$GLAB_HINT"
fi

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

printf '\nLogin is interactive. If not logged in yet, type these in Claude Code (or a terminal):\n'
if have gh; then printf '  ! gh auth login\n'; fi
if have glab; then printf '  ! glab auth login --hostname gitlab.com\n'; fi
printf '\n'
git-platform-mcp doctor
