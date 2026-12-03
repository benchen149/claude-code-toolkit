import json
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
            "repo", "view", self.repo,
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

    def _json(self, *args: str, **kwargs):
        return json.loads(self._gh(*args, **kwargs))

    @staticmethod
    def _login(item: dict) -> str | None:
        return (item.get("author") or {}).get("login")

    def list_issues(
        self, state: str = "open", labels: list[str] | None = None, limit: int = 30
    ) -> list[dict]:
        args = ["issue", "list", "--repo", self.repo, "--state", state, "--limit", str(limit)]
        for label in labels or []:
            args += ["--label", label]
        raw = self._json(*args, "--json", "number,title,state,url,labels")
        return [
            {"number": i["number"], "title": i["title"], "state": i["state"],
             "url": i["url"], "labels": [lb["name"] for lb in i["labels"]]}
            for i in raw
        ]

    def view_issue(self, number: int) -> dict:
        raw = self._json(
            "issue", "view", str(number), "--repo", self.repo,
            "--json", "number,title,state,url,body,labels,comments",
        )
        return {
            "number": raw["number"], "title": raw["title"], "state": raw["state"],
            "url": raw["url"], "body": raw["body"],
            "labels": [lb["name"] for lb in raw["labels"]],
            "comments": [
                {"author": self._login(c), "body": c["body"], "createdAt": c["createdAt"]}
                for c in raw["comments"]
            ],
        }

    def list_prs(self, state: str = "open", limit: int = 30) -> list[dict]:
        raw = self._json(
            "pr", "list", "--repo", self.repo, "--state", state, "--limit", str(limit),
            "--json", "number,title,state,url,headRefName,baseRefName",
        )
        return [
            {"number": p["number"], "title": p["title"], "state": p["state"], "url": p["url"],
             "head": p["headRefName"], "base": p["baseRefName"]}
            for p in raw
        ]

    def view_pr(self, number: int) -> dict:
        p = self._json(
            "pr", "view", str(number), "--repo", self.repo,
            "--json", "number,title,state,url,body,headRefName,baseRefName,isCrossRepository",
        )
        return {
            "number": p["number"], "title": p["title"], "state": p["state"], "url": p["url"],
            "body": p["body"], "head": p["headRefName"], "base": p["baseRefName"],
            "from_fork": p["isCrossRepository"],
        }

    def pr_checks(self, number: int) -> list[dict]:
        # gh exits 1 when a check failed (or none exist) and 8 while checks are pending
        out = self._gh(
            "pr", "checks", str(number), "--repo", self.repo,
            "--json", "name,state,bucket,link,workflow", ok_codes=(0, 1, 8),
        )
        if not out.strip():
            # no checks: exit 1 with empty stdout. A missing PR looks the same, so confirm it exists.
            self.view_pr(number)
            return []
        return [
            {k: c.get(k) for k in ("name", "state", "bucket", "link", "workflow")}
            for c in json.loads(out)
        ]

    def pr_comments(self, number: int) -> list[dict]:
        raw = self._json(
            "pr", "view", str(number), "--repo", self.repo, "--json", "comments,reviews"
        )
        comments = [
            {"author": self._login(c), "body": c["body"], "createdAt": c["createdAt"],
             "kind": "comment"}
            for c in raw["comments"]
        ]
        reviews = [
            {"author": self._login(r), "body": r["body"], "createdAt": r["submittedAt"],
             "kind": "review"}
            for r in raw["reviews"]
        ]
        return comments + reviews
