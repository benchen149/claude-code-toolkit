import os
import subprocess

from .errors import GitPlatformError

INSTALL_HINTS: dict[str, str] = {
    "git": "install git, e.g. `sudo apt install git`",
    "gh": "install the GitHub CLI: https://github.com/cli/cli#installation",
    "glab": "install glab from the official .deb (verify checksums.txt), not the snap: https://gitlab.com/gitlab-org/cli/-/releases",
    "claude": "install Claude Code: https://claude.com/claude-code",
}


def run(
    args: list[str],
    cwd: str | None = None,
    timeout: float = 60.0,
    ok_codes: tuple[int, ...] = (0,),
) -> str:
    """Run a command (no shell) and return its stripped stdout."""
    if cwd is not None and not os.path.isdir(cwd):
        raise GitPlatformError(f"working directory does not exist: {cwd}")
    try:
        # stdin is the MCP JSON-RPC channel: children must never read it or prompt
        proc = subprocess.run(
            args,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
            stdin=subprocess.DEVNULL,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        )
    except FileNotFoundError:
        hint = INSTALL_HINTS.get(os.path.basename(args[0]))
        msg = f"command not found: {args[0]}"
        raise GitPlatformError(f"{msg} ({hint})" if hint else msg) from None
    except subprocess.TimeoutExpired:
        raise GitPlatformError(
            f"command timed out after {timeout}s: {' '.join(args)}"
        ) from None
    if proc.returncode not in ok_codes:
        detail = proc.stderr.strip() or proc.stdout.strip()
        raise GitPlatformError(
            f"`{' '.join(args)}` failed (exit {proc.returncode}): {detail}"
        )
    return proc.stdout.strip()
