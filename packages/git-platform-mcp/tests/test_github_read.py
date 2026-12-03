import json

import pytest

from git_platform_mcp.errors import GitPlatformError
from git_platform_mcp.providers.github import GitHubProvider


def make(fake_run, responses):
    fake = fake_run(responses)
    return GitHubProvider("o/r", run=fake), fake


def test_list_issues_normalizes_labels_and_filters(fake_run):
    raw = [{"number": 1, "title": "feat: a", "state": "OPEN", "url": "u1",
            "labels": [{"name": "bug"}, {"name": "x"}]}]
    p, fake = make(fake_run, {("gh", "issue", "list"): json.dumps(raw)})
    assert p.list_issues(state="all", labels=["bug", "x"], limit=5) == [
        {"number": 1, "title": "feat: a", "state": "OPEN", "url": "u1", "labels": ["bug", "x"]}
    ]
    assert fake.calls == [[
        "gh", "issue", "list", "--repo", "o/r", "--state", "all", "--limit", "5",
        "--label", "bug", "--label", "x",
        "--json", "number,title,state,url,labels",
    ]]


def test_view_issue_flattens_comment_authors(fake_run):
    raw = {"number": 2, "title": "t", "state": "OPEN", "url": "u", "body": "b",
           "labels": [], "comments": [
               {"author": {"login": "ann"}, "body": "hi", "createdAt": "2026-01-01T00:00:00Z"}]}
    p, fake = make(fake_run, {("gh", "issue", "view"): json.dumps(raw)})
    result = p.view_issue(2)
    assert result["comments"] == [
        {"author": "ann", "body": "hi", "createdAt": "2026-01-01T00:00:00Z"}
    ]
    assert result["labels"] == [] and result["body"] == "b"
    assert fake.calls == [[
        "gh", "issue", "view", "2", "--repo", "o/r",
        "--json", "number,title,state,url,body,labels,comments",
    ]]


def test_list_prs_renames_branch_fields(fake_run):
    raw = [{"number": 7, "title": "t", "state": "OPEN", "url": "u",
            "headRefName": "34-x", "baseRefName": "develop"}]
    p, fake = make(fake_run, {("gh", "pr", "list"): json.dumps(raw)})
    assert p.list_prs() == [
        {"number": 7, "title": "t", "state": "OPEN", "url": "u", "head": "34-x", "base": "develop"}
    ]
    assert fake.calls == [[
        "gh", "pr", "list", "--repo", "o/r", "--state", "open", "--limit", "30",
        "--json", "number,title,state,url,headRefName,baseRefName",
    ]]


def test_view_pr_has_head_and_base(fake_run):
    raw = {"number": 7, "title": "t", "state": "MERGED", "url": "u", "body": "b",
           "headRefName": "34-x", "baseRefName": "develop", "isCrossRepository": False}
    p, fake = make(fake_run, {("gh", "pr", "view"): json.dumps(raw)})
    assert p.view_pr(7) == {"number": 7, "title": "t", "state": "MERGED", "url": "u",
                            "body": "b", "head": "34-x", "base": "develop", "from_fork": False}
    assert fake.calls == [[
        "gh", "pr", "view", "7", "--repo", "o/r",
        "--json", "number,title,state,url,body,headRefName,baseRefName,isCrossRepository",
    ]]


def test_pr_comments_merges_comments_and_reviews(fake_run):
    raw = {
        "comments": [{"author": {"login": "ann"}, "body": "c", "createdAt": "t1"}],
        "reviews": [{"author": {"login": "bob"}, "body": "r", "submittedAt": "t2"}],
    }
    p, fake = make(fake_run, {("gh", "pr", "view"): json.dumps(raw)})
    assert p.pr_comments(7) == [
        {"author": "ann", "body": "c", "createdAt": "t1", "kind": "comment"},
        {"author": "bob", "body": "r", "createdAt": "t2", "kind": "review"},
    ]
    assert fake.calls == [["gh", "pr", "view", "7", "--repo", "o/r", "--json", "comments,reviews"]]


CHECK = {"name": "ci", "state": "SUCCESS", "bucket": "pass", "link": "l", "workflow": "w"}


def test_pr_checks_passing(fake_run):
    p, fake = make(fake_run, {("gh", "pr", "checks"): json.dumps([CHECK])})
    assert p.pr_checks(7) == [CHECK]
    assert fake.calls == [[
        "gh", "pr", "checks", "7", "--repo", "o/r",
        "--json", "name,state,bucket,link,workflow",
    ]]


def test_pr_checks_accepts_failing_and_pending_exit_codes(fake_run):
    failing = dict(CHECK, state="FAILURE", bucket="fail")
    p, fake = make(fake_run, {("gh", "pr", "checks"): json.dumps([failing])})
    assert p.pr_checks(7) == [failing]
    assert fake.kwargs_for(["gh", "pr", "checks"])["ok_codes"] == (0, 1, 8)


PR_JSON = json.dumps({"number": 7, "title": "t", "state": "OPEN", "url": "u", "body": "b",
                      "headRefName": "34-x", "baseRefName": "develop", "isCrossRepository": False})


def test_pr_checks_with_no_checks_returns_empty_list(fake_run):
    # real gh: exit 1, message on stderr, empty stdout
    p, fake = make(fake_run, {("gh", "pr", "checks"): "", ("gh", "pr", "view"): PR_JSON})
    assert p.pr_checks(7) == []
    assert fake.calls[-1][:4] == ["gh", "pr", "view", "7"]  # existence was verified


def test_pr_checks_empty_output_for_missing_pr_raises(fake_run):
    p, _ = make(fake_run, {
        ("gh", "pr", "checks"): "",
        ("gh", "pr", "view"): GitPlatformError("could not resolve to a PullRequest"),
    })
    with pytest.raises(GitPlatformError):
        p.pr_checks(999)


def test_pr_checks_other_errors_propagate(fake_run):
    p, _ = make(fake_run, {("gh", "pr", "checks"): GitPlatformError("HTTP 404")})
    with pytest.raises(GitPlatformError):
        p.pr_checks(7)


def test_view_pr_reports_a_fork(fake_run):
    raw = {"number": 7, "title": "t", "state": "OPEN", "url": "u", "body": "b",
           "headRefName": "34-x", "baseRefName": "develop", "isCrossRepository": True}
    p, _ = make(fake_run, {("gh", "pr", "view"): json.dumps(raw)})
    assert p.view_pr(7)["from_fork"] is True
