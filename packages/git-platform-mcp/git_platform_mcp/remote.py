import re
from dataclasses import dataclass
from typing import Literal

from . import runner
from .errors import GitPlatformError

_SCP_RE = re.compile(r"[\w.-]+@([^:/\s]+):(.+)")
_URL_RE = re.compile(r"(?:https?|ssh|git)://(?:[^@/]+@)?([^/:]+)(?::\d+)?/(.+)")
_PLATFORMS = {"github.com": "github", "gitlab.com": "gitlab"}


@dataclass(frozen=True)
class RemoteInfo:
    platform: Literal["github", "gitlab"]
    host: str
    path: str


def parse_remote_url(url: str) -> RemoteInfo:
    match = _SCP_RE.fullmatch(url.strip()) or _URL_RE.fullmatch(url.strip())
    if not match:
        raise GitPlatformError(f"cannot parse remote URL: {url!r}")
    host = match.group(1).lower()
    path = match.group(2).rstrip("/").removesuffix(".git")
    platform = _PLATFORMS.get(host)
    if platform is None:
        raise GitPlatformError(
            f"unsupported git host {host!r} (only github.com and gitlab.com)"
        )
    return RemoteInfo(platform, host, path)


def detect_remote(cwd: str | None = None, run=runner.run) -> RemoteInfo:
    try:
        url = run(["git", "remote", "get-url", "origin"], cwd=cwd)
    except GitPlatformError as exc:
        raise GitPlatformError(f"cannot read the 'origin' remote: {exc}") from None
    return parse_remote_url(url)
