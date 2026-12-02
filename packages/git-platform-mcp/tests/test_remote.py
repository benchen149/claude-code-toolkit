import pytest

from git_platform_mcp.errors import GitPlatformError
from git_platform_mcp.remote import RemoteInfo, detect_remote, parse_remote_url

GH = RemoteInfo("github", "github.com", "benchen149/claude-code-toolkit")


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/benchen149/claude-code-toolkit.git",
        "https://github.com/benchen149/claude-code-toolkit",
        "https://github.com/benchen149/claude-code-toolkit/",
        "git@github.com:benchen149/claude-code-toolkit.git",
        "ssh://git@github.com/benchen149/claude-code-toolkit.git",
        "https://GitHub.com/benchen149/claude-code-toolkit",
    ],
)
def test_github_url_variants(url):
    assert parse_remote_url(url) == GH


def test_gitlab_url_keeps_nested_groups():
    info = parse_remote_url("https://gitlab.com/g/p.git")
    assert (info.platform, info.path) == ("gitlab", "g/p")
    assert parse_remote_url("git@gitlab.com:a/b/c.git").path == "a/b/c"


@pytest.mark.parametrize("url", ["https://example.com/o/r.git", ""])
def test_unknown_host_or_empty_raises(url):
    with pytest.raises(GitPlatformError):
        parse_remote_url(url)


def test_detect_remote_reads_origin():
    calls = []

    def fake_run(args, cwd=None, **kw):
        calls.append((args, cwd))
        return "git@github.com:benchen149/claude-code-toolkit.git"

    assert detect_remote("/some/dir", run=fake_run) == GH
    assert calls == [(["git", "remote", "get-url", "origin"], "/some/dir")]


def test_detect_remote_without_origin_mentions_origin():
    def fake_run(args, cwd=None, **kw):
        raise GitPlatformError("error: No such remote 'origin'")

    with pytest.raises(GitPlatformError) as exc:
        detect_remote(None, run=fake_run)
    assert "origin" in str(exc.value)
