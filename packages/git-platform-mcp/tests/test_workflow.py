import pytest

from git_platform_mcp import workflow
from git_platform_mcp.errors import GitPlatformError
from git_platform_mcp.remote import RemoteInfo

REMOTE = RemoteInfo("github", "github.com", "o/r")


class FakeProvider:
    def __init__(self, pr=None, default="main", auth=True):
        self.pr = pr or {"head": "34-add-x", "base": "develop", "from_fork": False}
        self.default, self.auth = default, auth
        self.merged, self.created_issues, self.created_prs = [], [], []
        self.closed_issues, self.closed_prs = [], []

    def auth_ok(self): return self.auth
    def default_branch(self): return self.default
    def view_pr(self, number): return self.pr
    def merge_pr(self, number): self.merged.append(number)
    def create_issue(self, title, body):
        self.created_issues.append((title, body))
        return {"number": 1, "url": "u"}
    def create_pr(self, title, body, head, base):
        self.created_prs.append((title, body, head, base))
        return {"number": 2, "url": "u"}
    def close_issue(self, n): self.closed_issues.append(n)
    def close_pr(self, n): self.closed_prs.append(n)


GIT_OK = {("git",): ""}


def test_start_feature_branch_runs_expected_git_commands(fake_run):
    fake = fake_run(GIT_OK)
    result = workflow.start_feature_branch(34, "add-x", run=fake)
    assert result == {"branch": "34-add-x"}
    assert fake.calls == [
        ["git", "checkout", "develop"],
        ["git", "pull", "origin", "develop"],
        ["git", "checkout", "-b", "34-add-x"],
    ]


def test_start_feature_branch_bad_slug_runs_no_git(fake_run):
    fake = fake_run(GIT_OK)
    with pytest.raises(GitPlatformError):
        workflow.start_feature_branch(34, "Bad Slug", run=fake)
    assert fake.calls == []


def test_create_issue_validates_title_before_calling_provider():
    p = FakeProvider()
    with pytest.raises(GitPlatformError):
        workflow.create_issue(p, "新增功能", "b")
    assert p.created_issues == []
    assert workflow.create_issue(p, "feat: x", "b") == {"number": 1, "url": "u"}
    assert p.created_issues == [("feat: x", "b")]


@pytest.mark.parametrize("head", ["develop", "main", "feature/x"])
def test_merge_pr_refuses_non_feature_heads(fake_run, head):
    p = FakeProvider(pr={"head": head, "base": "develop", "from_fork": False})
    fake = fake_run(GIT_OK)
    with pytest.raises(GitPlatformError):
        workflow.merge_pr(p, 7, run=fake)
    assert p.merged == []
    assert fake.calls == []


def merge_responses(remote_has_branch=True, local_has_branch=True):
    return {
        ("git", "ls-remote"): "abc\trefs/heads/34-add-x" if remote_has_branch else "",
        ("git", "branch", "--list"): "  34-add-x" if local_has_branch else "",
        ("git",): "",
    }


def test_merge_pr_happy_path_cleans_remote_and_local(fake_run):
    p, fake = FakeProvider(), fake_run(merge_responses())
    result = workflow.merge_pr(p, 7, run=fake)
    assert p.merged == [7]
    assert fake.calls == [
        ["git", "ls-remote", "--heads", "origin", "34-add-x"],
        ["git", "push", "origin", "--delete", "34-add-x"],
        ["git", "checkout", "develop"],
        ["git", "pull", "origin", "develop"],
        ["git", "branch", "--list", "34-add-x"],
        ["git", "branch", "-d", "34-add-x"],
    ]
    assert result == {"merged": 7, "branch": "34-add-x",
                      "remote_deleted": True, "local_cleaned": True}


def test_merge_pr_without_local_cleanup(fake_run):
    p, fake = FakeProvider(), fake_run(merge_responses())
    result = workflow.merge_pr(p, 7, cleanup_local=False, run=fake)
    assert fake.calls == [
        ["git", "ls-remote", "--heads", "origin", "34-add-x"],
        ["git", "push", "origin", "--delete", "34-add-x"],
    ]
    assert result["local_cleaned"] is False and result["remote_deleted"] is True


def test_merge_pr_when_remote_branch_already_auto_deleted(fake_run):
    p, fake = FakeProvider(), fake_run(merge_responses(remote_has_branch=False))
    result = workflow.merge_pr(p, 7, run=fake)
    assert ["git", "push", "origin", "--delete", "34-add-x"] not in fake.calls
    assert result["remote_deleted"] is False and result["local_cleaned"] is True


def test_merge_pr_skips_local_delete_when_branch_absent(fake_run):
    p, fake = FakeProvider(), fake_run(merge_responses(local_has_branch=False))
    result = workflow.merge_pr(p, 7, run=fake)
    assert ["git", "branch", "-d", "34-add-x"] not in fake.calls
    assert result["local_cleaned"] is True


def test_create_sync_pr_body_closes_each_issue():
    p = FakeProvider()
    workflow.create_sync_pr(p, [34, 35])
    assert p.created_prs == [
        ("chore: sync develop changes to main", "Closes #34\nCloses #35", "develop", "main")
    ]


def test_create_sync_pr_requires_issues():
    with pytest.raises(GitPlatformError):
        workflow.create_sync_pr(FakeProvider(), [])


def test_close_issues_and_prs():
    p = FakeProvider()
    assert workflow.close_issues(p, [1, 2]) == [1, 2]
    assert workflow.close_prs(p, [3]) == [3]
    assert p.closed_issues == [1, 2] and p.closed_prs == [3]


def test_detect_repo_warns_on_non_main_default_and_missing_develop(fake_run):
    p = FakeProvider(default="master")
    fake = fake_run({("git", "ls-remote"): ""})
    info = workflow.detect_repo(p, REMOTE, run=fake)
    assert info["platform"] == "github" and info["repo"] == "o/r"
    assert info["default_branch"] == "master" and info["has_develop"] is False
    assert info["authenticated"] is True and info["warnings"]
    assert fake.kwargs_for(["git", "ls-remote"])["ok_codes"] == (0, 2)


def test_detect_repo_with_develop_has_no_warnings(fake_run):
    fake = fake_run({("git", "ls-remote"): "abc\trefs/heads/develop"})
    info = workflow.detect_repo(FakeProvider(), REMOTE, run=fake)
    assert info["has_develop"] is True and info["warnings"] == []


def test_merge_pr_cleanup_failure_says_the_pr_was_merged(fake_run):
    p = FakeProvider()
    fake = fake_run({
        ("git", "ls-remote"): "abc\trefs/heads/34-add-x",
        ("git", "push"): "",
        ("git", "checkout"): GitPlatformError("local changes would be overwritten"),
    })
    with pytest.raises(GitPlatformError) as exc:
        workflow.merge_pr(p, 7, run=fake)
    assert p.merged == [7]
    assert "merged" in str(exc.value) and "local changes" in str(exc.value)


def test_detect_repo_when_not_logged_in_still_reports_it(fake_run):
    class LoggedOut(FakeProvider):
        def default_branch(self):
            raise GitPlatformError("gh: To get started with GitHub CLI, please run: gh auth login")

    fake = fake_run({})
    info = workflow.detect_repo(LoggedOut(auth=False), REMOTE, run=fake)
    assert info["authenticated"] is False
    assert info["default_branch"] is None and info["has_develop"] is None
    assert any("gh auth login" in w for w in info["warnings"])
    assert fake.calls == []


def test_detect_repo_logged_out_on_gitlab_suggests_glab(fake_run):
    gitlab = RemoteInfo("gitlab", "gitlab.com", "g/p")
    info = workflow.detect_repo(FakeProvider(auth=False), gitlab, run=fake_run({}))
    assert any("glab auth login --hostname gitlab.com" in w for w in info["warnings"])
    assert not any("gh auth login" in w.replace("glab auth login", "") for w in info["warnings"])


@pytest.mark.parametrize("head", ["34-add-x", "develop"])
def test_merge_pr_refuses_a_fork_pr_before_doing_anything(fake_run, head):
    p = FakeProvider(pr={"head": head, "base": "develop", "from_fork": True})
    fake = fake_run(GIT_OK)
    with pytest.raises(GitPlatformError, match="fork"):
        workflow.merge_pr(p, 7, run=fake)
    assert p.merged == []
    assert fake.calls == []
