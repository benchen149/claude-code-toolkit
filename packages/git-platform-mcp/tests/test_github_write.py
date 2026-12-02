import pytest

from git_platform_mcp.errors import GitPlatformError
from git_platform_mcp.providers.github import GitHubProvider

URL = "https://github.com/o/r/issues/12"


def make(fake_run, responses):
    fake = fake_run(responses)
    return GitHubProvider("o/r", cwd="/work", run=fake), fake


def test_create_issue(fake_run):
    p, fake = make(fake_run, {("gh", "issue", "create"): URL})
    assert p.create_issue("feat: x", "body") == {"number": 12, "url": URL}
    assert fake.calls == [
        ["gh", "issue", "create", "--repo", "o/r", "--title", "feat: x", "--body", "body"]
    ]
    assert fake.kwargs_for(["gh"])["cwd"] == "/work"


def test_create_issue_unparseable_output_raises(fake_run):
    p, _ = make(fake_run, {("gh", "issue", "create"): "something odd"})
    with pytest.raises(GitPlatformError):
        p.create_issue("feat: x", "b")


def test_create_pr(fake_run):
    p, fake = make(
        fake_run, {("gh", "pr", "create"): "https://github.com/o/r/pull/7"}
    )
    assert p.create_pr("t", "b", "34-x", "develop") == {
        "number": 7,
        "url": "https://github.com/o/r/pull/7",
    }
    assert fake.calls == [
        ["gh", "pr", "create", "--repo", "o/r", "--title", "t", "--body", "b",
         "--head", "34-x", "--base", "develop"]
    ]


def test_merge_pr_does_not_delete_branch(fake_run):
    p, fake = make(fake_run, {("gh", "pr", "merge"): ""})
    p.merge_pr(7)
    assert fake.calls == [["gh", "pr", "merge", "7", "--repo", "o/r", "--merge"]]


def test_close_issue_and_pr(fake_run):
    p, fake = make(fake_run, {("gh", "issue", "close"): "", ("gh", "pr", "close"): ""})
    p.close_issue(3)
    p.close_pr(3)
    assert fake.calls == [
        ["gh", "issue", "close", "3", "--repo", "o/r"],
        ["gh", "pr", "close", "3", "--repo", "o/r"],
    ]


def test_default_branch(fake_run):
    p, fake = make(fake_run, {("gh", "repo", "view"): "main"})
    assert p.default_branch() == "main"
    assert fake.calls == [
        ["gh", "repo", "view", "--repo", "o/r", "--json", "defaultBranchRef",
         "-q", ".defaultBranchRef.name"]
    ]


def test_auth_ok(fake_run):
    ok, _ = make(fake_run, {("gh", "auth", "status"): "logged in"})
    assert ok.auth_ok() is True
    bad, _ = make(fake_run, {("gh", "auth", "status"): GitPlatformError("not logged in")})
    assert bad.auth_ok() is False
