import asyncio

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from git_platform_mcp import server
from git_platform_mcp.errors import GitPlatformError
from git_platform_mcp.remote import RemoteInfo

TOOLS = {
    "detect_repo", "create_issue", "start_feature_branch", "create_pr", "merge_pr",
    "close_issues", "close_prs", "create_sync_pr", "list_issues", "view_issue",
    "list_prs", "view_pr", "pr_checks", "pr_comments",
}
GITHUB = RemoteInfo("github", "github.com", "o/r")
GITLAB = RemoteInfo("gitlab", "gitlab.com", "g/p")


def tools():
    return asyncio.run(server.build_server().list_tools())


def call(name, args=None):
    return asyncio.run(server.build_server().call_tool(name, args or {}))


def test_all_tools_registered():
    assert {t.name for t in tools()} == TOOLS


def test_every_tool_accepts_cwd():
    for t in tools():
        assert "cwd" in t.input_schema["properties"], t.name


def test_gitlab_remote_uses_gitlab_provider(monkeypatch):
    class Stub:
        def __init__(self, repo, cwd=None):
            self.repo = repo

        def list_issues(self, state="open", labels=None, limit=30):
            return [{"repo": self.repo}]

    monkeypatch.setattr(server, "detect_remote", lambda cwd=None: GITLAB)
    monkeypatch.setattr(server, "GitLabProvider", Stub)
    assert call("list_issues").structured_content == {"result": [{"repo": "g/p"}]}


def test_no_origin_error_reaches_the_tool_caller(monkeypatch):
    def boom(cwd=None):
        raise GitPlatformError("cannot read the 'origin' remote: no such remote")

    monkeypatch.setattr(server, "detect_remote", boom)
    with pytest.raises(ToolError, match="origin"):
        call("list_issues")


def test_tool_delegates_to_provider(monkeypatch):
    class Stub:
        def __init__(self, repo, cwd=None):
            self.repo, self.cwd = repo, cwd

        def list_issues(self, state="open", labels=None, limit=30):
            return [{"number": 1, "state": state, "repo": self.repo, "cwd": self.cwd}]

    monkeypatch.setattr(server, "detect_remote", lambda cwd=None: GITHUB)
    monkeypatch.setattr(server, "GitHubProvider", Stub)
    result = call("list_issues", {"state": "all", "cwd": "/w"})
    assert result.structured_content == {
        "result": [{"number": 1, "state": "all", "repo": "o/r", "cwd": "/w"}]
    }


def descriptions():
    return {t.name: (t.description or "") for t in tools()}


def test_cwd_parameter_is_documented():
    for t in tools():
        assert t.input_schema["properties"]["cwd"].get("description"), t.name


def test_merge_pr_description_explains_merge_style_and_issue_closing():
    d = descriptions()["merge_pr"]
    assert "merge commit" in d
    assert "does not close" in d and "create_sync_pr" in d


def test_list_prs_description_lists_states():
    d = descriptions()["list_prs"]
    for state in ("open", "closed", "merged", "all"):
        assert state in d


def test_create_issue_description_lists_types():
    d = descriptions()["create_issue"]
    for t in ("feat", "fix", "chore", "docs", "refactor", "test", "ci", "build", "perf", "style"):
        assert t in d


def test_base_defaults_are_explained():
    d = descriptions()
    for name in ("create_pr", "start_feature_branch"):
        assert "develop" in d[name] and "not the default branch" in d[name]


def test_merge_pr_description_warns_it_does_not_wait_for_ci():
    assert "does not wait for CI" in descriptions()["merge_pr"]


def test_merge_pr_description_says_forks_are_refused():
    assert "fork" in descriptions()["merge_pr"]
