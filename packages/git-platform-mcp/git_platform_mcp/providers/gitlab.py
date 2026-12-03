import json
import re

from .. import runner
from ..errors import GitPlatformError


class GitLabProvider:
    """gitlab.com through `glab`. Merge requests are exposed as `pr`."""

    def __init__(self, repo: str, cwd: str | None = None, run=runner.run):
        self.repo = repo
        self.cwd = cwd
        self._run = run

    def _glab(self, *args: str, **kwargs) -> str:
        return self._run(["glab", *args], cwd=self.cwd, **kwargs)

    def _json(self, *args: str):
        return json.loads(self._glab(*args))

    def _created(self, output: str) -> dict:
        url = output.strip().splitlines()[-1] if output.strip() else ""
        match = re.search(r"/(\d+)$", url)
        if not match:
            raise GitPlatformError(f"could not find the created number in glab output: {output!r}")
        return {"number": int(match.group(1)), "url": url}

    def _mr(self, number: int) -> dict:
        return self._json("mr", "view", str(number), "-R", self.repo, "--output", "json")

    def auth_ok(self) -> bool:
        try:
            self._glab("auth", "status", "--hostname", "gitlab.com")
        except GitPlatformError:
            return False
        return True

    def default_branch(self) -> str:
        return self._json("repo", "view", self.repo, "--output", "json")["default_branch"]

    def create_issue(self, title: str, body: str) -> dict:
        return self._created(self._glab(
            "issue", "create", "-R", self.repo, "--title", title, "--description", body, "--yes"
        ))

    def create_pr(self, title: str, body: str, head: str, base: str) -> dict:
        # GitLab projects often delete the source branch on merge by default, which would
        # delete `develop` on a sync MR. Branch deletion is done by the workflow instead.
        return self._created(self._glab(
            "mr", "create", "-R", self.repo, "--source-branch", head, "--target-branch", base,
            "--title", title, "--description", body, "--remove-source-branch=false", "--yes",
        ))

    def merge_pr(self, number: int) -> None:
        # --auto-merge defaults to true and would only schedule the merge
        self._glab("mr", "merge", str(number), "-R", self.repo, "--auto-merge=false", "--yes")
        state = self._mr(number)["state"]
        if state != "merged":
            raise GitPlatformError(f"MR !{number} was not merged (state: {state})")

    def close_issue(self, number: int) -> None:
        self._glab("issue", "close", str(number), "-R", self.repo)

    def close_pr(self, number: int) -> None:
        self._glab("mr", "close", str(number), "-R", self.repo)
