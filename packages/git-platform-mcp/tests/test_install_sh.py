import os
import stat
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "install.sh"


def fake_bin(tmp_path: Path, names: list[str], log: Path, fail_args: dict | None = None):
    """Create fake executables that append 'name args' to `log`."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    for name in names:
        exe = bin_dir / name
        exe.write_text(
            f'#!/bin/bash\necho "{name} $*" >> "{log}"\n'
            + ('[ "$1 $2" = "mcp get" ] && exit 1\n' if name == "claude" else "")
            + "exit 0\n"
        )
        exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
    return bin_dir


def run_script(bin_dir: Path):
    # PATH holds only the fakes: the script must work with shell builtins alone
    env = {"PATH": str(bin_dir)}
    return subprocess.run(["/bin/bash", str(SCRIPT)], env=env, capture_output=True, text=True)


def test_syntax_is_valid():
    assert subprocess.run(["bash", "-n", str(SCRIPT)]).returncode == 0


def test_missing_prerequisites_only_prints_install_commands(tmp_path):
    log = tmp_path / "calls.log"
    # pipx and sudo exist, git/gh/glab/claude do not
    bin_dir = fake_bin(tmp_path, ["pipx", "sudo"], log)
    result = run_script(bin_dir)
    assert result.returncode != 0
    out = result.stdout + result.stderr
    assert "sudo apt" in out and "gh" in out
    assert "https://gitlab.com/gitlab-org/cli/-/releases" in out
    assert not log.exists(), f"nothing may be executed, got: {log.read_text()}"


def test_all_prerequisites_present_installs_and_registers(tmp_path):
    log = tmp_path / "calls.log"
    bin_dir = fake_bin(
        tmp_path, ["git", "gh", "glab", "pipx", "claude", "git-platform-mcp"], log
    )
    result = run_script(bin_dir)
    assert result.returncode == 0, result.stdout + result.stderr
    calls = log.read_text().splitlines()
    package_dir = str(SCRIPT.parent)
    assert f"pipx install --force {package_dir}" in calls
    assert "claude mcp add --scope user git-platform -- git-platform-mcp" in calls
    assert "git-platform-mcp doctor" in calls
    assert "! gh auth login" in result.stdout
    assert "! glab auth login --hostname gitlab.com" in result.stdout


@pytest.mark.parametrize("present,absent", [("gh", "glab"), ("glab", "gh")])
def test_one_platform_cli_is_enough_to_install(tmp_path, present, absent):
    log = tmp_path / "calls.log"
    bin_dir = fake_bin(tmp_path, ["git", present, "pipx", "claude", "git-platform-mcp"], log)
    result = run_script(bin_dir)
    assert result.returncode == 0, result.stdout + result.stderr
    assert f"optional: {absent}" in result.stdout
    assert f"pipx install --force {SCRIPT.parent}" in log.read_text().splitlines()
    assert f"! {present} auth login" in result.stdout
    assert f"! {absent} auth login" not in result.stdout


def test_other_prerequisites_are_still_required(tmp_path):
    log = tmp_path / "calls.log"
    bin_dir = fake_bin(tmp_path, ["gh", "glab", "pipx", "claude"], log)  # no git
    assert run_script(bin_dir).returncode != 0
    assert not log.exists()
