import json

import pytest

from git_platform_mcp.errors import GitPlatformError
from git_platform_mcp.providers.gitlab import GitLabProvider


def make(fake_run, responses, repo="g/p"):
    fake = fake_run(responses)
    return GitLabProvider(repo, run=fake), fake


ISSUE = {"iid": 1, "title": "feat: a", "state": "opened", "web_url": "u1", "labels": ["bug"],
         "description": "d"}
MR = {"iid": 7, "title": "t", "state": "merged", "web_url": "u", "description": None,
      "source_branch": "34-x", "target_branch": "develop",
      "source_project_id": 1, "target_project_id": 1}


def note(body, system=False):
    return {"body": body, "system": system, "author": {"username": "ann"}, "created_at": "t1"}


def test_list_issues(fake_run):
    p, fake = make(fake_run, {("glab", "issue", "list"): json.dumps([ISSUE])})
    assert p.list_issues("all", ["bug"], 5) == [
        {"number": 1, "title": "feat: a", "state": "OPEN", "url": "u1", "labels": ["bug"]}
    ]
    assert fake.calls == [["glab", "issue", "list", "-R", "g/p", "--per-page", "5",
                           "--all", "--label", "bug", "-O", "json"]]


@pytest.mark.parametrize("state,flags", [("open", []), ("closed", ["--closed"]), ("all", ["--all"])])
def test_list_issues_states(fake_run, state, flags):
    p, fake = make(fake_run, {("glab", "issue", "list"): "[]"})
    assert p.list_issues(state) == []
    assert fake.calls == [["glab", "issue", "list", "-R", "g/p", "--per-page", "30", *flags, "-O", "json"]]


@pytest.mark.parametrize("state", ["merged", "bogus"])
def test_list_issues_rejects_unknown_state(fake_run, state):
    p, fake = make(fake_run, {})
    with pytest.raises(GitPlatformError):
        p.list_issues(state)
    assert fake.calls == []


@pytest.mark.parametrize("state,flags", [
    ("open", []), ("closed", ["--closed"]), ("merged", ["--merged"]), ("all", ["--all"])])
def test_list_prs_states(fake_run, state, flags):
    p, fake = make(fake_run, {("glab", "mr", "list"): json.dumps([MR])})
    assert p.list_prs(state) == [
        {"number": 7, "title": "t", "state": "MERGED", "url": "u", "head": "34-x", "base": "develop"}
    ]
    assert fake.calls == [["glab", "mr", "list", "-R", "g/p", "--per-page", "30", *flags,
                           "--output", "json"]]


def test_view_pr_with_null_description(fake_run):
    p, fake = make(fake_run, {("glab", "mr", "view"): json.dumps(MR)})
    assert p.view_pr(7) == {"number": 7, "title": "t", "state": "MERGED", "url": "u",
                            "body": "", "head": "34-x", "base": "develop", "from_fork": False}


def test_view_issue_drops_system_notes(fake_run):
    raw = dict(ISSUE, Notes=[note("mentioned in !1", system=True), note("hi")])
    p, fake = make(fake_run, {("glab", "issue", "view"): json.dumps(raw)})
    result = p.view_issue(1)
    assert result["comments"] == [{"author": "ann", "body": "hi", "createdAt": "t1"}]
    assert result["body"] == "d" and result["labels"] == ["bug"] and result["number"] == 1
    assert fake.calls == [["glab", "issue", "view", "1", "-R", "g/p", "--comments",
                           "--per-page", "100", "--output", "json"]]


def test_view_issue_with_null_notes(fake_run):
    p, _ = make(fake_run, {("glab", "issue", "view"): json.dumps(dict(ISSUE, Notes=None))})
    assert p.view_issue(1)["comments"] == []


def test_pr_comments(fake_run):
    raw = [note("added 1 commit", system=True), note("lgtm")]
    p, fake = make(fake_run, {("glab", "api"): json.dumps(raw)})
    assert p.pr_comments(7) == [{"author": "ann", "body": "lgtm", "createdAt": "t1", "kind": "comment"}]
    assert fake.calls == [["glab", "api", "projects/g%2Fp/merge_requests/7/notes?sort=asc&per_page=100"]]


def test_pr_checks_without_pipeline_is_empty(fake_run):
    p, fake = make(fake_run, {("glab", "mr", "view"): json.dumps(dict(MR, head_pipeline=None))})
    assert p.pr_checks(7) == []
    assert len(fake.calls) == 1


def job(status):
    return {"name": f"j-{status}", "stage": "test", "status": status, "web_url": "w",
            "allow_failure": False}


@pytest.mark.parametrize("status,bucket", [
    ("success", "pass"), ("failed", "fail"), ("running", "pending"), ("pending", "pending"),
    ("created", "pending"), ("preparing", "pending"), ("waiting_for_resource", "pending"),
    ("scheduled", "pending"), ("skipped", "skipping"), ("manual", "skipping"), ("canceled", "cancel")])
def test_pr_checks_maps_job_status(fake_run, status, bucket):
    p, _ = make(fake_run, {
        ("glab", "mr", "view"): json.dumps(dict(MR, head_pipeline={"id": 9, "status": status})),
        ("glab", "api"): json.dumps([job(status)]),
    })
    assert p.pr_checks(7) == [{"name": f"j-{status}", "state": status.upper(), "bucket": bucket,
                               "link": "w", "workflow": "test"}]


def test_nested_group_path_is_fully_encoded(fake_run):
    p, fake = make(fake_run, {
        ("glab", "mr", "view"): json.dumps(dict(MR, head_pipeline={"id": 9})),
        ("glab", "api"): "[]",
    }, repo="a/b/c")
    p.pr_checks(7)
    p.pr_comments(7)
    apis = [c[2] for c in fake.calls if c[1] == "api"]
    assert apis == ["projects/a%2Fb%2Fc/pipelines/9/jobs?per_page=100",
                    "projects/a%2Fb%2Fc/merge_requests/7/notes?sort=asc&per_page=100"]


def test_pr_checks_failed_pipeline_without_jobs_is_not_reported_as_no_ci(fake_run):
    pipeline = {"id": 9, "status": "failed", "web_url": "pw"}
    p, _ = make(fake_run, {
        ("glab", "mr", "view"): json.dumps(dict(MR, head_pipeline=pipeline)),
        ("glab", "api"): "[]",
    })
    assert p.pr_checks(7) == [{"name": "pipeline", "state": "FAILED", "bucket": "fail",
                               "link": "pw", "workflow": "pipeline"}]


def test_pr_checks_allowed_failure_does_not_count_as_fail(fake_run):
    p, _ = make(fake_run, {
        ("glab", "mr", "view"): json.dumps(dict(MR, head_pipeline={"id": 9, "status": "success"})),
        ("glab", "api"): json.dumps([dict(job("failed"), allow_failure=True)]),
    })
    [check] = p.pr_checks(7)
    assert check["bucket"] == "skipping" and check["state"] == "FAILED"


@pytest.mark.parametrize("source", [2, None])  # None: the fork was deleted
def test_view_pr_reports_a_fork(fake_run, source):
    p, _ = make(fake_run, {("glab", "mr", "view"): json.dumps(dict(MR, source_project_id=source))})
    assert p.view_pr(7)["from_fork"] is True
