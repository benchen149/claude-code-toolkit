import shutil
from dataclasses import dataclass

from . import runner
from .errors import GitPlatformError


@dataclass
class Check:
    name: str
    ok: bool
    detail: str
    hint: str | None = None


def run_checks(which=shutil.which, run=runner.run) -> list[Check]:
    checks = []
    for name in ("git", "gh", "claude"):
        path = which(name)
        checks.append(
            Check(name, True, path)
            if path
            else Check(name, False, "not found", runner.INSTALL_HINTS[name])
        )
    if not which("gh"):
        checks.append(Check("gh login", False, "gh is not installed", runner.INSTALL_HINTS["gh"]))
        return checks
    try:
        run(["gh", "auth", "status"])
        checks.append(Check("gh login", True, "logged in"))
    except GitPlatformError:
        checks.append(Check("gh login", False, "not logged in", "run: ! gh auth login"))
    return checks


def format_report(checks: list[Check]) -> str:
    lines = []
    for c in checks:
        line = f"[{'ok' if c.ok else 'FAIL'}] {c.name}: {c.detail}"
        if c.hint:
            line += f"\n       -> {c.hint}"
        lines.append(line)
    return "\n".join(lines)
