import re

from .. import runner
from ..errors import GitPlatformError


class GitHubProvider:
    def __init__(self, repo: str, cwd: str | None = None, run=runner.run):
        self.repo = repo
        self.cwd = cwd
        self._run = run

    def _gh(self, *args: str, **kwargs) -> str:
        return self._run(["gh", *args], cwd=self.cwd, **kwargs)

    def _created(self, output: str) -> dict:
        url = output.strip().splitlines()[-1] if output.strip() else ""
        match = re.search(r"/(\d+)$", url)
        if not match:
            raise GitPlatformError(f"could not find the created number in gh output: {output!r}")
        return {"number": int(match.group(1)), "url": url}

    def auth_ok(self) -> bool:
        try:
            self._gh("auth", "status")
        except GitPlatformError:
            return False
        return True

    def default_branch(self) -> str:
        return self._gh(
            "repo", "view", "--repo", self.repo,
            "--json", "defaultBranchRef", "-q", ".defaultBranchRef.name",
        )

    def create_issue(self, title: str, body: str) -> dict:
        return self._created(
            self._gh("issue", "create", "--repo", self.repo, "--title", title, "--body", body)
        )

    def create_pr(self, title: str, body: str, head: str, base: str) -> dict:
        return self._created(
            self._gh(
                "pr", "create", "--repo", self.repo, "--title", title, "--body", body,
                "--head", head, "--base", base,
            )
        )

    def merge_pr(self, number: int) -> None:
        self._gh("pr", "merge", str(number), "--repo", self.repo, "--merge")

    def close_issue(self, number: int) -> None:
        self._gh("issue", "close", str(number), "--repo", self.repo)

    def close_pr(self, number: int) -> None:
        self._gh("pr", "close", str(number), "--repo", self.repo)
