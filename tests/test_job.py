"""The reap job: what droidlock admin reap-agent prints, and how droidlock reads a saved job."""

import os
import plistlib
import sys

import pytest

from droidlock import job
from droidlock.cli import main


def test_reap_agent_prints_a_launchd_job_on_macos(capsys, monkeypatch):
    monkeypatch.setattr(job, "LAUNCHD", True)
    assert main(["admin", "reap-agent"]) == 0
    out = capsys.readouterr().out
    assert out == job.launchd(job.program(sys.argv[0]))
    saved = plistlib.loads(out.encode())
    assert saved == {
        "Label": "droidlock.reap",
        "ProgramArguments": [sys.executable, "-m", "droidlock", "reap"],
        "StartInterval": 300,
        "RunAtLoad": True,
        "AbandonProcessGroup": True,
        "ProcessType": "Background",
    }
    # The directory exists only after a program has saved a job of its own there.
    assert "mkdir -p ~/Library/LaunchAgents\n" in out
    assert "launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/droidlock.reap.plist" in out


def test_reap_agent_prints_a_crontab_line_elsewhere(capsys, monkeypatch):
    monkeypatch.setattr(job, "LAUNCHD", False)
    assert main(["admin", "reap-agent"]) == 0
    comment, line = capsys.readouterr().out.splitlines()
    assert comment.startswith("# droidlock reap job")
    assert line == f"*/5 * * * * {sys.executable} -m droidlock reap >/dev/null"


def test_the_job_runs_the_droidlock_that_printed_it(tmp_path, monkeypatch):
    program = tmp_path / "bin" / "droidlock"
    program.parent.mkdir()
    program.write_text("#!/bin/sh\n")
    program.chmod(0o755)
    link = tmp_path / "link" / "droidlock"
    link.parent.mkdir()
    link.symlink_to(program)
    # The link stays, so that an upgrade that moves its target keeps the job working.
    assert job.program(str(link)) == (str(link),)
    monkeypatch.chdir(tmp_path)
    assert job.program("bin/droidlock") == (str(program),)
    # As python -m droidlock, or a file that is not droidlock: this Python with -m droidlock.
    assert job.program("/somewhere/droidlock/__main__.py") == (sys.executable, "-m", "droidlock")
    program.chmod(0o644)
    assert job.program(str(program)) == (sys.executable, "-m", "droidlock")


def test_a_saved_launchd_job_names_its_droidlock():
    printed = job.launchd(("/opt/my tools/droidlock",))
    assert job.saved_launchd(printed) == ("/opt/my tools/droidlock",)
    for changed in (
        printed.replace("<integer>300</integer>", "<integer>600</integer>"),
        printed.replace("<true/>", "<false/>"),
        printed.replace("droidlock reap job", "a reap job"),
        "",
        "not a job",
        printed.replace("<string>reap</string>\n", ""),
    ):
        assert job.saved_launchd(changed) is None


def test_a_crontab_line_names_its_droidlock():
    line = job.cron_line(("/opt/my tools/droidlock",))
    assert line == "*/5 * * * * '/opt/my tools/droidlock' reap >/dev/null"
    assert job.saved_cron(f"MAILTO=me\n{line}\n0 * * * * backup\n") == (
        ("/opt/my tools/droidlock",),
        True,
    )
    assert job.saved_cron("*/10 * * * * /opt/droidlock reap\n") == (None, True)
    assert job.saved_cron("# */5 * * * * /opt/droidlock reap\n0 * * * * backup\n") == (None, False)


def test_launchctl_and_crontab_answer_through_the_runner():
    calls = []

    def run(command):
        calls.append(command)
        return {"launchctl": (113, ""), "crontab": (1, "")}[os.path.basename(command[0])]

    assert job.loaded(run) is False
    assert job.crontab(run) == ""
    assert calls == [
        ["/bin/launchctl", "print", f"gui/{os.getuid()}/droidlock.reap"],
        ["crontab", "-l"],
    ]
    assert job.crontab(lambda command: (0, "* * * * * x\n")) == "* * * * * x\n"


def test_a_program_that_cannot_run_is_an_error(tmp_path):
    with pytest.raises(job.JobError, match="crontab-of-no-system is not on the PATH"):
        job.run_program(["crontab-of-no-system", "-l"])
    with pytest.raises(job.JobError, match=f"{tmp_path}/launchctl does not exist"):
        job.run_program([str(tmp_path / "launchctl"), "print"])
    assert job.run_program([sys.executable, "-c", "print('x'); raise SystemExit(3)"]) == (3, "x\n")
