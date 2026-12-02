import os

import pytest

from git_platform_mcp.errors import GitPlatformError
from git_platform_mcp.runner import INSTALL_HINTS, run


def test_run_returns_stripped_stdout():
    assert run(["echo", "hi"]) == "hi"


def test_missing_binary_mentions_install_hint(monkeypatch):
    with pytest.raises(GitPlatformError) as exc:
        run(["gh-does-not-exist"])
    assert "gh-does-not-exist" in str(exc.value)

    monkeypatch.setenv("PATH", "")
    with pytest.raises(GitPlatformError) as exc:
        run(["gh"])
    assert INSTALL_HINTS["gh"] in str(exc.value)


def test_nonzero_exit_raises_with_stderr():
    with pytest.raises(GitPlatformError) as exc:
        run(["bash", "-c", "echo bad >&2; exit 3"])
    assert "bad" in str(exc.value)


def test_ok_codes_allows_nonzero():
    assert run(["bash", "-c", "echo x; exit 8"], ok_codes=(0, 8)) == "x"


def test_timeout_raises():
    with pytest.raises(GitPlatformError) as exc:
        run(["sleep", "5"], timeout=0.2)
    assert "timed out" in str(exc.value)


def test_nonexistent_cwd_raises():
    with pytest.raises(GitPlatformError):
        run(["echo", "x"], cwd="/no/such/dir")


def test_subprocess_stdin_is_devnull():
    # the MCP server's own stdin is the JSON-RPC channel; children must not read it
    read_end, write_end = os.pipe()
    saved = os.dup(0)
    os.dup2(read_end, 0)  # make our own stdin a pipe, like a real stdio server
    try:
        assert run(["bash", "-c", "readlink /proc/self/fd/0"]) == "/dev/null"
    finally:
        os.dup2(saved, 0)
        for fd in (saved, read_end, write_end):
            os.close(fd)


def test_git_never_prompts_on_the_terminal():
    assert run(["bash", "-c", "echo $GIT_TERMINAL_PROMPT"]) == "0"
