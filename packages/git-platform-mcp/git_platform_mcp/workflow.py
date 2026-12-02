from . import runner
from .conventions import (
    assert_deletable,
    feature_branch_name,
    is_feature_branch,
    validate_issue_title,
)
from .errors import GitPlatformError
from .providers.base import Provider
from .remote import RemoteInfo


def detect_repo(
    provider: Provider, remote: RemoteInfo, *, cwd: str | None = None, run=runner.run
) -> dict:
    default = provider.default_branch()
    # exit code 2 = no matching ref: not an error, develop just doesn't exist
    out = run(
        ["git", "ls-remote", "--exit-code", "--heads", "origin", "develop"],
        cwd=cwd, ok_codes=(0, 2),
    )
    warnings = []
    if default != "main":
        warnings.append(f"default branch is {default!r}; the workflow expects 'main'")
    return {
        "platform": remote.platform,
        "repo": remote.path,
        "default_branch": default,
        "has_develop": bool(out.strip()),
        "authenticated": provider.auth_ok(),
        "warnings": warnings,
    }


def create_issue(provider: Provider, title: str, body: str) -> dict:
    return provider.create_issue(validate_issue_title(title), body)


def start_feature_branch(
    issue: int, slug: str, base: str = "develop", *, cwd: str | None = None, run=runner.run
) -> dict:
    branch = feature_branch_name(issue, slug)
    run(["git", "checkout", base], cwd=cwd)
    run(["git", "pull", "origin", base], cwd=cwd)
    run(["git", "checkout", "-b", branch], cwd=cwd)
    return {"branch": branch}


def create_pr(
    provider: Provider, title: str, body: str, head: str, base: str = "develop"
) -> dict:
    return provider.create_pr(title, body, head, base)


def merge_pr(
    provider: Provider,
    number: int,
    cleanup_local: bool = True,
    *,
    cwd: str | None = None,
    run=runner.run,
) -> dict:
    pr = provider.view_pr(number)
    head, base = pr["head"], pr["base"]
    assert_deletable(head)
    if not is_feature_branch(head):
        raise GitPlatformError(
            f"refusing to merge PR #{number}: head {head!r} is not a '{{issue}}-{{slug}}' feature branch"
        )
    provider.merge_pr(number)

    # GitHub may already have auto-deleted the head branch
    remote_deleted = False
    if run(["git", "ls-remote", "--heads", "origin", head], cwd=cwd).strip():
        run(["git", "push", "origin", "--delete", head], cwd=cwd)
        remote_deleted = True

    if cleanup_local:
        run(["git", "checkout", base], cwd=cwd)
        run(["git", "pull", "origin", base], cwd=cwd)
        if run(["git", "branch", "--list", head], cwd=cwd).strip():
            run(["git", "branch", "-d", head], cwd=cwd)
    return {
        "merged": number,
        "branch": head,
        "remote_deleted": remote_deleted,
        "local_cleaned": cleanup_local,
    }


def close_issues(provider: Provider, numbers: list[int]) -> list[int]:
    for number in numbers:
        provider.close_issue(number)
    return numbers


def close_prs(provider: Provider, numbers: list[int]) -> list[int]:
    for number in numbers:
        provider.close_pr(number)
    return numbers


def create_sync_pr(provider: Provider, issues: list[int]) -> dict:
    if not issues:
        raise GitPlatformError(
            "a sync PR needs at least one issue number so 'Closes #N' closes it on main"
        )
    body = "\n".join(f"Closes #{n}" for n in issues)
    return provider.create_pr("chore: sync develop changes to main", body, "develop", "main")
