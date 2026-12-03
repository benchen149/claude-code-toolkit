import re

from .errors import GitPlatformError

PROTECTED_BRANCHES: frozenset[str] = frozenset({"main", "develop"})

_TITLE_RE = re.compile(
    r"(feat|fix|chore|docs|refactor|test|ci|build|perf|style)(\(.+\))?: .+"
)
_CJK_RE = re.compile("[　-鿿가-힯＀-￯]")
_SLUG_RE = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
_FEATURE_BRANCH_RE = re.compile(r"\d+-[a-z0-9]+(-[a-z0-9]+)*")


def validate_issue_title(title: str) -> str:
    if _CJK_RE.search(title):
        raise GitPlatformError(f"issue title must be English (found CJK characters): {title!r}")
    if not _TITLE_RE.fullmatch(title):
        raise GitPlatformError(
            f"issue title must look like 'type: description' "
            f"(feat|fix|chore|docs|refactor|test|ci|build|perf|style): {title!r}"
        )
    return title


def feature_branch_name(issue: int, slug: str) -> str:
    if issue <= 0:
        raise GitPlatformError(f"issue number must be positive: {issue}")
    if not _SLUG_RE.fullmatch(slug):
        raise GitPlatformError(
            f"slug must be lowercase letters/digits separated by '-': {slug!r}"
        )
    return f"{issue}-{slug}"


def is_feature_branch(name: str) -> bool:
    return _FEATURE_BRANCH_RE.fullmatch(name) is not None


def assert_deletable(branch: str) -> None:
    if branch in PROTECTED_BRANCHES:
        raise GitPlatformError(f"refusing to delete protected branch: {branch}")
