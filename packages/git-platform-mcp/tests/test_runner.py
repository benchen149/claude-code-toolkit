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
