from typing import Annotated

from mcp.server.mcpserver import MCPServer
from pydantic import Field

from . import workflow
from .providers.base import Provider
from .providers.github import GitHubProvider
from .providers.gitlab import GitLabProvider
from .remote import RemoteInfo, detect_remote


Cwd = Annotated[
    str | None,
    Field(description="Directory of the git repo to act on; defaults to the server's working directory"),
]


def provider_for(cwd: str | None) -> tuple[Provider, RemoteInfo]:
    info = detect_remote(cwd)
    provider = {"github": GitHubProvider, "gitlab": GitLabProvider}[info.platform]
    return provider(info.path, cwd), info


def build_server() -> MCPServer:
    server = MCPServer("git-platform")

    @server.tool()
    def detect_repo(cwd: Cwd = None) -> dict:
        """Detect platform, repo, default branch, whether `develop` exists and login state."""
        provider, info = provider_for(cwd)
        return workflow.detect_repo(provider, info, cwd=cwd)

    @server.tool()
    def create_issue(title: str, body: str, cwd: Cwd = None) -> dict:
        """Open an issue. The title must be English and look like 'type: description', where type is one of feat, fix, chore, docs, refactor, test, ci, build, perf, style."""
        return workflow.create_issue(provider_for(cwd)[0], title, body)

    @server.tool()
    def start_feature_branch(
        issue: int, slug: str, base: str = "develop", cwd: Cwd = None
    ) -> dict:
        """Check out `base`, pull it, and create the `{issue}-{slug}` branch. `base` defaults to develop (the integration branch), not the default branch main."""
        return workflow.start_feature_branch(issue, slug, base, cwd=cwd)

    @server.tool()
    def create_pr(
        title: str, body: str, head: str, base: str = "develop", cwd: Cwd = None
    ) -> dict:
        """Open a pull request (merge request on GitLab) from `head` into `base`. `base` defaults to develop (the integration branch), not the default branch main."""
        return workflow.create_pr(provider_for(cwd)[0], title, body, head, base)

    @server.tool()
    def merge_pr(number: int, cleanup_local: bool = True, cwd: Cwd = None) -> dict:
        """Merge a feature-branch PR with a merge commit, delete its remote branch, optionally clean up locally. It merges immediately and does not wait for CI; check pr_checks first. Pull requests from a fork are refused. Merging into develop does not close the issues it mentions (Closes #N only works on the default branch): open a develop -> main PR with create_sync_pr, or call close_issues."""
        return workflow.merge_pr(provider_for(cwd)[0], number, cleanup_local, cwd=cwd)

    @server.tool()
    def close_issues(numbers: list[int], cwd: Cwd = None) -> list[int]:
        """Close one or more issues."""
        return workflow.close_issues(provider_for(cwd)[0], numbers)

    @server.tool()
    def close_prs(numbers: list[int], cwd: Cwd = None) -> list[int]:
        """Close one or more pull requests without merging."""
        return workflow.close_prs(provider_for(cwd)[0], numbers)

    @server.tool()
    def create_sync_pr(issues: list[int], cwd: Cwd = None) -> dict:
        """Open the develop -> main PR whose body closes the given issues."""
        return workflow.create_sync_pr(provider_for(cwd)[0], issues)

    @server.tool()
    def list_issues(
        state: str = "open",
        labels: list[str] | None = None,
        limit: int = 30,
        cwd: Cwd = None,
    ) -> list[dict]:
        """List issues, filtered by state (open/closed/all) and labels."""
        return provider_for(cwd)[0].list_issues(state, labels, limit)

    @server.tool()
    def view_issue(number: int, cwd: Cwd = None) -> dict:
        """Show one issue with its comments."""
        return provider_for(cwd)[0].view_issue(number)

    @server.tool()
    def list_prs(state: str = "open", limit: int = 30, cwd: Cwd = None) -> list[dict]:
        """List pull requests, filtered by state: open, closed, merged or all."""
        return provider_for(cwd)[0].list_prs(state, limit)

    @server.tool()
    def view_pr(number: int, cwd: Cwd = None) -> dict:
        """Show one pull request."""
        return provider_for(cwd)[0].view_pr(number)

    @server.tool()
    def pr_checks(number: int, cwd: Cwd = None) -> list[dict]:
        """CI check status of a pull request (empty list when it has none)."""
        return provider_for(cwd)[0].pr_checks(number)

    @server.tool()
    def pr_comments(number: int, cwd: Cwd = None) -> list[dict]:
        """Comments and review messages of a pull request."""
        return provider_for(cwd)[0].pr_comments(number)

    return server
