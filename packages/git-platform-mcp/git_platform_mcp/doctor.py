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
    optional: bool = False  # not needed on this machine; does not fail the run


_LOGINS = {
    "gh": (["gh", "auth", "status"], "run: ! gh auth login"),
    "glab": (["glab", "auth", "status", "--hostname", "gitlab.com"],
             "run: ! glab auth login --hostname gitlab.com"),
}


def _tool_check(name: str, which) -> Check:
    path = which(name)
    if not path:
        return Check(name, False, "not found", runner.INSTALL_HINTS[name])
    # the strictly confined glab snap cannot read repos outside $HOME
    if name == "glab" and path.startswith("/snap/"):
        return Check(name, False, f"{path} is the snap package (sandboxed)", runner.INSTALL_HINTS[name])
    return Check(name, True, path)


def _login_check(name: str, which, run) -> Check:
    command, hint = _LOGINS[name]
    if not which(name):
        return Check(f"{name} login", False, f"{name} is not installed", runner.INSTALL_HINTS[name])
    try:
        run(command)
    except GitPlatformError:
        return Check(f"{name} login", False, "not logged in", hint)
    return Check(f"{name} login", True, "logged in")


def run_checks(which=shutil.which, run=runner.run) -> list[Check]:
    checks = [_tool_check(name, which) for name in ("git", "gh", "glab", "claude")]
    checks += [_login_check(name, which, run) for name in _LOGINS]
    # one platform CLI is enough: a missing one only matters when both are missing
    missing = [name for name in _LOGINS if not which(name)]
    if len(missing) == 1:
        for check in checks:
            if check.name in (missing[0], f"{missing[0]} login"):
                check.optional = True
    return checks


def format_report(checks: list[Check]) -> str:
    lines = []
    for c in checks:
        status = "ok" if c.ok else "skip" if c.optional else "FAIL"
        line = f"[{status}] {c.name}: {c.detail}"
        if c.hint:
            line += f"\n       -> {c.hint}"
        lines.append(line)
    return "\n".join(lines)
