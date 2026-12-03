import json
import re
from urllib.parse import quote

from .. import runner
from ..errors import GitPlatformError


_STATES = {"opened": "OPEN", "closed": "CLOSED", "merged": "MERGED"}
_ISSUE_FLAGS = {"open": [], "closed": ["--closed"], "all": ["--all"]}
_MR_FLAGS = {"open": [], "closed": ["--closed"], "merged": ["--merged"], "all": ["--all"]}
_BUCKETS = {
    "success": "pass", "failed": "fail", "canceled": "cancel",
    "skipped": "skipping", "manual": "skipping",
    "running": "pending", "pending": "pending", "created": "pending", "preparing": "pending",
    "waiting_for_resource": "pending", "scheduled": "pending",
}


def _state(raw: str) -> str:
    return _STATES.get(raw, raw.upper())


def _flags(table: dict, state: str) -> list[str]:
    if state not in table:
        raise GitPlatformError(f"unknown state {state!r}; use one of: {', '.join(table)}")
    return table[state]


def _comments(notes: list[dict] | None) -> list[dict]:
    """Human comments only: GitLab mixes system activity into notes."""
    return [
        {"author": (n.get("author") or {}).get("username"), "body": n["body"],
         "createdAt": n["created_at"]}
        for n in notes or [] if not n.get("system")
    ]


def _summary(item: dict) -> dict:
    return {"number": item["iid"], "title": item["title"], "state": _state(item["state"]),
            "url": item["web_url"]}


def _check(name, status, link, workflow, allow_failure=False) -> dict:
    bucket = _BUCKETS.get(status, "pending")
    if bucket == "fail" and allow_failure:
        bucket = "skipping"  # the pipeline still passes
    return {"name": name, "state": status.upper(), "bucket": bucket, "link": link,
            "workflow": workflow}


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

    def _api(self, path: str):
        return self._json("api", f"projects/{quote(self.repo, safe='')}/{path}")

    def list_issues(
        self, state: str = "open", labels: list[str] | None = None, limit: int = 30
    ) -> list[dict]:
        args = ["issue", "list", "-R", self.repo, "--per-page", str(limit),
                *_flags(_ISSUE_FLAGS, state)]
        for label in labels or []:
            args += ["--label", label]
        # `issue list` takes -O for JSON (-F means something else there)
        raw = self._json(*args, "-O", "json")
        return [{**_summary(i), "labels": i.get("labels") or []} for i in raw]

    def view_issue(self, number: int) -> dict:
        raw = self._json(
            "issue", "view", str(number), "-R", self.repo, "--comments",
            "--per-page", "100", "--output", "json",
        )
        return {**_summary(raw), "body": raw.get("description") or "",
                "labels": raw.get("labels") or [], "comments": _comments(raw.get("Notes"))}

    def list_prs(self, state: str = "open", limit: int = 30) -> list[dict]:
        raw = self._json(
            "mr", "list", "-R", self.repo, "--per-page", str(limit),
            *_flags(_MR_FLAGS, state), "--output", "json",
        )
        return [{**_summary(m), "head": m["source_branch"], "base": m["target_branch"]} for m in raw]

    def view_pr(self, number: int) -> dict:
        m = self._mr(number)
        return {**_summary(m), "body": m.get("description") or "",
                "head": m["source_branch"], "base": m["target_branch"],
                "from_fork": m["source_project_id"] != m["target_project_id"]}

    def pr_checks(self, number: int) -> list[dict]:
        pipeline = self._mr(number).get("head_pipeline")
        if not pipeline:
            return []
        jobs = self._api(f"pipelines/{pipeline['id']}/jobs?per_page=100")
        if not jobs:
            # e.g. invalid CI YAML: the pipeline failed without jobs, which is not "no CI"
            status = pipeline.get("status", "pending")
            return [_check("pipeline", status, pipeline.get("web_url"), "pipeline")]
        return [
            _check(j["name"], j["status"], j["web_url"], j["stage"], j.get("allow_failure", False))
            for j in jobs
        ]

    def pr_comments(self, number: int) -> list[dict]:
        notes = self._api(f"merge_requests/{number}/notes?sort=asc&per_page=100")
        return [{**c, "kind": "comment"} for c in _comments(notes)]
