import pytest

from git_platform_mcp import cli, doctor
from git_platform_mcp.doctor import Check, format_report, run_checks
from git_platform_mcp.errors import GitPlatformError


LOGGED_IN = {("gh", "auth", "status"): "ok", ("glab", "auth", "status"): "ok"}


def which_all(name):
    return f"/usr/bin/{name}"


def by_name(checks):
    return {c.name: c for c in checks}


def test_everything_present_and_logged_in(fake_run):
    checks = run_checks(which=which_all, run=fake_run(LOGGED_IN))
    assert all(c.ok for c in checks)
    assert {"git", "gh", "glab", "claude", "gh login", "glab login"} <= set(by_name(checks))


def test_missing_gh_fails_login_check_too(fake_run):
    which = lambda name: None if name == "gh" else f"/usr/bin/{name}"
    checks = by_name(run_checks(which=which, run=fake_run(LOGGED_IN)))
    assert not checks["gh"].ok and checks["gh"].hint
    assert not checks["gh login"].ok and checks["gh login"].hint


def test_not_logged_in_hint_mentions_login_command(fake_run):
    fake = fake_run({**LOGGED_IN, ("gh", "auth", "status"): GitPlatformError("not logged in")})
    checks = by_name(run_checks(which=which_all, run=fake))
    assert not checks["gh login"].ok
    assert "gh auth login" in checks["gh login"].hint


def test_format_report_lists_every_check(fake_run):
    checks = run_checks(which=which_all, run=fake_run(LOGGED_IN))
    report = format_report(checks)
    for c in checks:
        assert c.name in report


def test_missing_glab_fails_login_check_too(fake_run):
    which = lambda name: None if name == "glab" else f"/usr/bin/{name}"
    checks = by_name(run_checks(which=which, run=fake_run(LOGGED_IN)))
    assert not checks["glab"].ok and checks["glab"].hint
    assert not checks["glab login"].ok and checks["glab login"].hint


def test_snap_glab_is_reported(fake_run):
    which = lambda name: "/snap/bin/glab" if name == "glab" else f"/usr/bin/{name}"
    checks = by_name(run_checks(which=which, run=fake_run(LOGGED_IN)))
    assert not checks["glab"].ok
    assert "snap" in checks["glab"].detail and checks["glab"].hint


def test_snap_gh_is_fine(fake_run):
    which = lambda name: "/snap/bin/gh" if name == "gh" else f"/usr/bin/{name}"
    assert by_name(run_checks(which=which, run=fake_run(LOGGED_IN)))["gh"].ok


def test_glab_not_logged_in_hint(fake_run):
    fake = fake_run({**LOGGED_IN, ("glab", "auth", "status"): GitPlatformError("no")})
    checks = by_name(run_checks(which=which_all, run=fake))
    assert "glab auth login --hostname gitlab.com" in checks["glab login"].hint


def without(*missing):
    return lambda name: None if name in missing else f"/usr/bin/{name}"


def passes(checks):
    return all(c.ok or c.optional for c in checks)


@pytest.mark.parametrize("absent", ["gh", "glab"])
def test_one_platform_cli_is_enough(fake_run, absent):
    checks = run_checks(which=without(absent), run=fake_run(LOGGED_IN))
    assert passes(checks)
    named = by_name(checks)
    for name in (absent, f"{absent} login"):
        assert named[name].optional and not named[name].ok and named[name].hint


def test_missing_both_platform_clis_fails(fake_run):
    checks = by_name(run_checks(which=without("gh", "glab"), run=fake_run({})))
    assert not checks["gh"].optional and not checks["glab"].optional


def test_installed_but_logged_out_still_fails(fake_run):
    fake = fake_run({**LOGGED_IN, ("glab", "auth", "status"): GitPlatformError("no")})
    assert not passes(run_checks(which=which_all, run=fake))


def test_snap_glab_still_fails_even_with_gh(fake_run):
    which = lambda name: "/snap/bin/glab" if name == "glab" else f"/usr/bin/{name}"
    assert not passes(run_checks(which=which, run=fake_run(LOGGED_IN)))


def test_report_marks_optional_items_as_skipped(fake_run):
    report = format_report(run_checks(which=without("glab"), run=fake_run(LOGGED_IN)))
    assert "[skip] glab" in report and "[FAIL]" not in report


@pytest.mark.parametrize("optional,code", [(True, 0), (False, 1)])
def test_doctor_exit_code_ignores_optional_items(monkeypatch, optional, code):
    checks = [Check("git", True, "x"), Check("glab", False, "not found", "hint", optional)]
    monkeypatch.setattr(doctor, "run_checks", lambda: checks)
    assert cli.main(["doctor"]) == code
