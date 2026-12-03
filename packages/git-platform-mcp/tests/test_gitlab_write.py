import json

import pytest

from git_platform_mcp.errors import GitPlatformError
from git_platform_mcp.providers.gitlab import GitLabProvider

ISSUE_URL = "https://gitlab.com/g/p/-/work_items/12"
MR_URL = "https://gitlab.com/g/p/-/merge_requests/7"


def make(fake_run, responses):
    fake = fake_run(responses)
    return GitLabProvider("g/p", cwd="/work", run=fake), fake


def test_auth_ok(fake_run):
    p, fake = make(fake_run, {("glab", "auth", "status"): ""})
    assert p.auth_ok() is True
    assert fake.calls == [["glab", "auth", "status", "--hostname", "gitlab.com"]]
    bad, _ = make(fake_run, {("glab", "auth", "status"): GitPlatformError("no token")})
    assert bad.auth_ok() is False


def test_default_branch(fake_run):
    p, fake = make(fake_run, {("glab", "repo", "view"): json.dumps({"default_branch": "main"})})
    assert p.default_branch() == "main"
    assert fake.calls == [["glab", "repo", "view", "g/p", "--output", "json"]]
    assert fake.kwargs_for(["glab"])["cwd"] == "/work"


def test_create_issue(fake_run):
    p, fake = make(fake_run, {("glab", "issue", "create"): ISSUE_URL})
    assert p.create_issue("feat: x", "b") == {"number": 12, "url": ISSUE_URL}
    assert fake.calls == [["glab", "issue", "create", "-R", "g/p", "--title", "feat: x",
                           "--description", "b", "--yes"]]


def test_create_issue_unparseable_output_raises(fake_run):
    p, _ = make(fake_run, {("glab", "issue", "create"): "odd"})
    with pytest.raises(GitPlatformError):
        p.create_issue("feat: x", "b")


def test_create_pr(fake_run):
    p, fake = make(fake_run, {("glab", "mr", "create"): MR_URL})
    assert p.create_pr("t", "b", "34-x", "develop") == {"number": 7, "url": MR_URL}
    assert fake.calls == [["glab", "mr", "create", "-R", "g/p", "--source-branch", "34-x",
                           "--target-branch", "develop", "--title", "t", "--description", "b",
                           "--remove-source-branch=false", "--yes"]]


def test_sync_pr_never_asks_gitlab_to_remove_develop(fake_run):
    p, fake = make(fake_run, {("glab", "mr", "create"): MR_URL})
    p.create_pr("chore: sync", "Closes #1", "develop", "main")
    assert "--remove-source-branch=false" in fake.calls[0]


def test_merge_pr_merges_now_and_verifies(fake_run):
    p, fake = make(fake_run, {
        ("glab", "mr", "merge"): "",
        ("glab", "mr", "view"): json.dumps({"state": "merged"}),
    })
    p.merge_pr(7)
    assert fake.calls == [
        ["glab", "mr", "merge", "7", "-R", "g/p", "--auto-merge=false", "--yes"],
        ["glab", "mr", "view", "7", "-R", "g/p", "--output", "json"],
    ]


def test_merge_pr_raises_when_not_actually_merged(fake_run):
    p, _ = make(fake_run, {
        ("glab", "mr", "merge"): "",
        ("glab", "mr", "view"): json.dumps({"state": "opened"}),
    })
    with pytest.raises(GitPlatformError, match="not merged"):
        p.merge_pr(7)


def test_close_issue_and_pr(fake_run):
    p, fake = make(fake_run, {("glab", "issue", "close"): "", ("glab", "mr", "close"): ""})
    p.close_issue(3)
    p.close_pr(3)
    assert fake.calls == [["glab", "issue", "close", "3", "-R", "g/p"],
                          ["glab", "mr", "close", "3", "-R", "g/p"]]
