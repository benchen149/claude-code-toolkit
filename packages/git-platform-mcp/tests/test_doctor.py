from git_platform_mcp.doctor import format_report, run_checks
from git_platform_mcp.errors import GitPlatformError


def which_all(name):
    return f"/usr/bin/{name}"


def by_name(checks):
    return {c.name: c for c in checks}


def test_everything_present_and_logged_in(fake_run):
    checks = run_checks(which=which_all, run=fake_run({("gh", "auth", "status"): "ok"}))
    assert all(c.ok for c in checks)
    assert {"git", "gh", "claude", "gh login"} <= set(by_name(checks))


def test_missing_gh_fails_login_check_too(fake_run):
    which = lambda name: None if name == "gh" else f"/usr/bin/{name}"
    checks = by_name(run_checks(which=which, run=fake_run({})))
    assert not checks["gh"].ok and checks["gh"].hint
    assert not checks["gh login"].ok and checks["gh login"].hint


def test_not_logged_in_hint_mentions_login_command(fake_run):
    fake = fake_run({("gh", "auth", "status"): GitPlatformError("not logged in")})
    checks = by_name(run_checks(which=which_all, run=fake))
    assert not checks["gh login"].ok
    assert "gh auth login" in checks["gh login"].hint


def test_format_report_lists_every_check(fake_run):
    checks = run_checks(which=which_all, run=fake_run({("gh", "auth", "status"): "ok"}))
    report = format_report(checks)
    for c in checks:
        assert c.name in report
