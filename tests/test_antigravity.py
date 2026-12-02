"""Antigravity sessions: one conversation-id per session, guard and store isolation."""

from __future__ import annotations

import importlib.util
import json
import os
import stat
import subprocess
from pathlib import Path

import pytest
from helpers import FakeSystem

from droidlock import doctor, install, printed
from droidlock.cli import main
from droidlock.config import HolderRules, load_config
from droidlock.console import holder_label
from droidlock.guard import check, check_gradle, events
from droidlock.history import REFUSED
from droidlock.identity import agent_from_env, find_holder
from droidlock.lease import Holder, SerialSeen, Session
from droidlock.store import Store

OWNER_A = "/work/tree-a"
OWNER_B = "/work/tree-b"
AGENT_PID = 800
SHELL = 801
SESSION_A = Session("antigravity", "conv-aaaa-1111")
SESSION_B = Session("antigravity", "conv-bbbb-2222")
ENV_A = {
    "ANTIGRAVITY_AGENT": "1",
    "AI_AGENT": "antigravity",
    "ANTIGRAVITY_CONVERSATION_ID": "conv-aaaa-1111",
}
ENV_B = {
    "ANTIGRAVITY_AGENT": "1",
    "AI_AGENT": "antigravity",
    "ANTIGRAVITY_CONVERSATION_ID": "conv-bbbb-2222",
}


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _load_file_module(filename, module_name):
    """Load a source file with hyphens in its name as a module."""
    src = Path(__file__).parent.parent / "src" / "droidlock" / filename
    spec = importlib.util.spec_from_file_location(module_name, src)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_shim = _load_file_module("agent-adb-shim.py", "agent_adb_shim")
_hook = _load_file_module("antigravity-hook.py", "antigravity_hook")


@pytest.fixture
def system():
    machine = FakeSystem()
    machine.spawn(AGENT_PID, program="/home/andres/.local/bin/agy")
    machine.spawn(SHELL, parent=AGENT_PID)
    machine.parents[os.getpid()] = SHELL
    return machine


@pytest.fixture
def config_path(tmp_path):
    return tmp_path / ".config" / "droidlock" / "config.toml"


def _holder(session, owner=OWNER_A):
    return Holder(owner, owner_pid=AGENT_PID, agent=session.agent, session=session.session_id)


def _lease(store, system, resource, serial, session, owner=OWNER_A):
    granted = store.acquire(resource, "emulator", _holder(session, owner))
    store.observe([SerialSeen(resource, "emulator", serial, system.now)])
    return granted


# ---------------------------------------------------------------------------
# identity.py
# ---------------------------------------------------------------------------


def test_agent_from_env_detects_antigravity_via_flag():
    assert agent_from_env(ENV_A) == "antigravity"


def test_agent_from_env_detects_antigravity_via_ai_agent():
    assert agent_from_env({"AI_AGENT": "antigravity", "ANTIGRAVITY_CONVERSATION_ID": "conv-x"}) == "antigravity"


def test_agent_from_env_requires_conversation_id_for_antigravity():
    assert agent_from_env({"ANTIGRAVITY_AGENT": "1"}) is None


def test_agent_from_env_still_detects_opencode():
    assert agent_from_env({"OPENCODE": "1", "OPENCODE_SESSION_ID": "ses_a"}) == "opencode"


def test_find_holder_reads_antigravity_session_without_process(tmp_path):
    (tmp_path / ".git").mkdir()
    machine = FakeSystem()
    machine.spawn(AGENT_PID, program="/home/andres/.local/bin/agy")
    machine.spawn(SHELL, parent=AGENT_PID)
    found = find_holder(
        machine.process_table(),
        HolderRules(),
        cwd=str(tmp_path),
        env=ENV_A,
        pid=SHELL,
    )
    assert (found.agent, found.session) == ("antigravity", "conv-aaaa-1111")


def test_find_holder_reads_antigravity_session_of_a_gradle_daemon(tmp_path):
    (tmp_path / ".git").mkdir()
    machine = FakeSystem()
    machine.spawn(900, program="/usr/lib/jvm/bin/java")
    found = find_holder(
        machine.process_table(),
        HolderRules(),
        cwd=str(tmp_path),
        env=ENV_A,
        pid=900,
        from_env=True,
    )
    assert (found.agent, found.session, found.owner_pid) == ("antigravity", "conv-aaaa-1111", None)


# ---------------------------------------------------------------------------
# store.py – two Antigravity conversations stay isolated
# ---------------------------------------------------------------------------


def test_two_antigravity_conversations_keep_separate_leases(state_dir, system):
    store = Store(state_dir, system)
    first = _lease(store, system, "emu-1", "emulator-5554", SESSION_A)
    second = _lease(store, system, "emu-2", "emulator-5556", SESSION_B)

    assert [e.resource for e in store.held_by(AGENT_PID, SESSION_A)] == ["emu-1"]
    assert [e.resource for e in store.held_by(AGENT_PID, SESSION_B)] == ["emu-2"]

    store.release_all(AGENT_PID, session=SESSION_B)
    assert [e.resource for e in store.held_by(AGENT_PID, SESSION_A)] == ["emu-1"]
    assert store.held_by(AGENT_PID, SESSION_B) == []
    assert first.lease_id != second.lease_id


# ---------------------------------------------------------------------------
# guard.py – session isolation
# ---------------------------------------------------------------------------


def test_a_command_of_another_antigravity_session_is_refused(state_dir, system):
    store = Store(state_dir, system)
    _lease(store, system, "emu-1", "emulator-5554", SESSION_B, OWNER_B)

    refused = check(["-s", "emulator-5554", "shell", "true"], load_config(), ENV_A, system, lambda: [])
    assert refused.verdict is not None
    assert refused.verdict.action == REFUSED
    assert "emulator-5554" in refused.verdict.text

    allowed = check(["-s", "emulator-5554", "shell", "true"], load_config(), ENV_B, system, lambda: [])
    assert allowed.verdict is None


def test_guard_event_carries_the_antigravity_session(state_dir, system):
    store = Store(state_dir, system)
    _lease(store, system, "emu-1", "emulator-5554", SESSION_B, OWNER_B)
    decision = check(["-s", "emulator-5554", "shell", "true"], load_config(), ENV_A, system, lambda: [])
    assert decision.verdict is not None
    found = events(decision.verdict, decision.verdict.caller.holder(), system.wall_clock())
    assert [event.session for event in found] == ["conv-aaaa-1111"]


def test_gradle_guard_uses_the_antigravity_session(state_dir, system):
    store = Store(state_dir, system)
    _lease(store, system, "emu-1", "emulator-5554", SESSION_B, OWNER_B)

    refused = check_gradle(
        [":app:installDebug"], load_config(),
        {**ENV_A, "ANDROID_SERIAL": "emulator-5554"}, system,
        listing=lambda: [], serials=("emulator-5554",),
    )
    assert refused.verdict is not None
    assert refused.verdict.action == REFUSED

    allowed = check_gradle(
        [":app:installDebug"], load_config(),
        {**ENV_B, "ANDROID_SERIAL": "emulator-5554"}, system,
        listing=lambda: [], serials=("emulator-5554",),
    )
    assert allowed.verdict is None


# ---------------------------------------------------------------------------
# console.py – holder_label shows the conversation prefix
# ---------------------------------------------------------------------------


def test_status_shows_the_antigravity_session(state_dir, system):
    store = Store(state_dir, system)
    _lease(store, system, "emu-1", "emulator-5554", SESSION_A)
    shown = holder_label(store.held_by(AGENT_PID, SESSION_A)[0])
    assert "antigravity" in shown
    assert "conv-aaa" in shown


# ---------------------------------------------------------------------------
# adb shim – detect_session (uses the env parameter, no monkeypatch needed)
# ---------------------------------------------------------------------------


def test_detect_session_picks_up_opencode():
    result = _shim.detect_session({"OPENCODE_SESSION_ID": "ses_x"})
    assert result is not None
    agent, session_id, extra = result
    assert agent == "opencode"
    assert session_id == "ses_x"
    assert extra["OPENCODE"] == "1"


def test_detect_session_picks_up_antigravity():
    result = _shim.detect_session({"ANTIGRAVITY_CONVERSATION_ID": "conv-aaaa", "ANTIGRAVITY_AGENT": "1"})
    assert result is not None
    agent, session_id, extra = result
    assert agent == "antigravity"
    assert session_id == "conv-aaaa"
    assert extra["ANTIGRAVITY_AGENT"] == "1"


def test_detect_session_picks_up_antigravity_via_ai_agent():
    result = _shim.detect_session({"ANTIGRAVITY_CONVERSATION_ID": "conv-x", "AI_AGENT": "antigravity"})
    assert result is not None
    assert result[0] == "antigravity"


def test_detect_session_opencode_takes_priority_over_antigravity():
    result = _shim.detect_session({
        "OPENCODE_SESSION_ID": "ses_x",
        "ANTIGRAVITY_CONVERSATION_ID": "conv-y",
        "ANTIGRAVITY_AGENT": "1",
    })
    assert result is not None
    assert result[0] == "opencode"


def test_detect_session_returns_none_outside_agent():
    assert _shim.detect_session({}) is None


# ---------------------------------------------------------------------------
# antigravity-hook.py – hook logic (subprocess monkeypatched)
# ---------------------------------------------------------------------------


def _pre(command, conversation_id="conv-test", cwd=None):
    return _hook.handle_pre_tool_use({
        "hookEventName": "PreToolUse",
        "conversationId": conversation_id,
        "cwd": cwd,
        "toolCall": {"name": "run_command", "args": {"CommandLine": command}},
    })


def test_hook_ignores_non_device_commands():
    assert _pre("echo hello") == {"decision": "ask"}


def test_hook_ignores_other_tools():
    result = _hook.handle_pre_tool_use({
        "hookEventName": "PreToolUse",
        "conversationId": "conv-test",
        "toolCall": {"name": "read_file", "args": {"Path": "/tmp/x"}},
    })
    assert result == {"decision": "ask"}


def test_hook_denies_kill_server():
    assert _pre("adb kill-server").get("decision") == "deny"


def test_hook_denies_emu_kill():
    assert _pre("adb emu kill").get("decision") == "deny"


def test_hook_denies_droidlock_admin():
    assert _pre("droidlock admin install-antigravity --yes").get("decision") == "deny"


def test_hook_is_device_command_detects_adb_shell():
    assert _hook.is_device_command("adb shell ls")


def test_hook_is_device_command_detects_gradle_install():
    assert _hook.is_device_command("./gradlew installDebug")


def test_hook_is_device_command_detects_maestro():
    assert _hook.is_device_command("maestro test flow.yaml")


def test_hook_is_device_command_ignores_adb_devices():
    assert not _hook.is_device_command("adb devices")


def test_hook_is_device_command_ignores_plain_shell():
    assert not _hook.is_device_command("ls -la")


def test_hook_acquires_lease_and_overwrites_command(monkeypatch, tmp_path):
    lease_data = {"parts": [{"lease_id": "lease-xyz", "serial": "emulator-5554"}]}

    def fake_run(args, capture_output, text, timeout, cwd=None, env=None):
        return subprocess.CompletedProcess(args, 0, stdout=json.dumps(lease_data), stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    result = _pre("adb shell ls", cwd=str(tmp_path))
    assert result["decision"] == "ask"
    new_cmd = result["overwrite"]["CommandLine"]
    assert "DROIDLOCK_LEASE=" in new_cmd
    assert "lease-xyz" in new_cmd
    assert "ANDROID_SERIAL=" in new_cmd
    assert "emulator-5554" in new_cmd
    assert "adb shell ls" in new_cmd


def test_hook_adopts_already_held_lease(monkeypatch):
    held_data = {"leases": [{"lease_id": "lease-held", "serial": "emulator-5556"}]}

    def fake_run(args, capture_output, text, timeout, cwd=None, env=None):
        return subprocess.CompletedProcess(args, 0, stdout=json.dumps(held_data), stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    result = _pre("adb shell ls")
    assert result["decision"] == "ask"
    assert "lease-held" in result["overwrite"]["CommandLine"]


def test_hook_denies_when_acquire_fails(monkeypatch):
    def fake_run(args, capture_output, text, timeout, cwd=None, env=None):
        return subprocess.CompletedProcess(args, 1, stdout="", stderr="held by other session")

    monkeypatch.setattr(subprocess, "run", fake_run)
    result = _pre("adb shell ls")
    assert result["decision"] == "deny"
    assert "droidlock" in result["reason"]


def test_hook_stop_releases_held_leases(monkeypatch):
    held_data = {"leases": [{"lease_id": "lease-xyz"}]}
    calls = []

    def fake_run(args, capture_output, text, timeout, cwd=None, env=None):
        calls.append(list(args))
        if "held" in args:
            return subprocess.CompletedProcess(args, 0, stdout=json.dumps(held_data), stderr="")
        return subprocess.CompletedProcess(args, 0, stdout="{}", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    result = _hook.handle_stop({"hookEventName": "Stop", "conversationId": "conv-test"})
    assert result == {}
    release_calls = [c for c in calls if "release" in c]
    assert len(release_calls) == 1
    assert "lease-xyz" in release_calls[0]


def test_hook_stop_no_op_when_no_leases(monkeypatch):
    def fake_run(args, capture_output, text, timeout, cwd=None, env=None):
        return subprocess.CompletedProcess(args, 0, stdout='{"leases": []}', stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    result = _hook.handle_stop({"hookEventName": "Stop", "conversationId": "conv-test"})
    assert result == {}


# ---------------------------------------------------------------------------
# install.py and doctor.py – Antigravity plugin
# ---------------------------------------------------------------------------


def _ag_options(home, config_path, **changes):
    settings = {
        "home": home,
        "sdk": home / "sdk",
        "adb": "/bin/sh",
        "config_path": config_path,
        "opencode": False,
        "antigravity": True,
    }
    settings.update(changes)
    return install.Options(**settings)


def test_antigravity_plan_includes_plugin_files(tmp_path, config_path):
    result = install.plan(_ag_options(tmp_path, config_path))
    paths = {action.path for action in result.actions}
    ag_dir = tmp_path / doctor.ANTIGRAVITY_PLUGIN_DIR
    assert ag_dir / "plugin.json" in paths
    assert ag_dir / "hooks.json" in paths
    assert ag_dir / "hook.py" in paths
    assert ag_dir / "skills" / "droidlock" / "SKILL.md" in paths


def test_antigravity_plan_does_not_include_opencode_plugin(tmp_path, config_path):
    result = install.plan(_ag_options(tmp_path, config_path))
    paths = {action.path for action in result.actions}
    assert not any(str(doctor.OPENCODE_PLUGIN_DIR) in str(p) for p in paths)


def test_antigravity_install_writes_correct_content(tmp_path, config_path):
    result = install.plan(_ag_options(tmp_path, config_path))
    install.apply(result)
    ag_dir = tmp_path / doctor.ANTIGRAVITY_PLUGIN_DIR
    assert json.loads((ag_dir / "plugin.json").read_text())["name"] == "droidlock"
    hooks = json.loads((ag_dir / "hooks.json").read_text())
    assert "droidlock" in hooks
    assert "PreToolUse" in hooks["droidlock"]
    assert "Stop" in hooks["droidlock"]
    assert (ag_dir / "hook.py").read_text().startswith("#!/usr/bin/env python3")
    # hook.py must be executable
    assert stat.S_IMODE((ag_dir / "hook.py").stat().st_mode) & 0o100
    skill = (ag_dir / "skills" / "droidlock" / "SKILL.md").read_text()
    assert "droidlock" in skill
    assert "acquire" in skill


def test_antigravity_second_install_changes_nothing(tmp_path, config_path):
    opts = _ag_options(tmp_path, config_path)
    install.apply(install.plan(opts))
    again = install.plan(opts)
    assert again.changes == []


def test_antigravity_uninstall_removes_plugin(tmp_path, config_path):
    opts = _ag_options(tmp_path, config_path)
    install.apply(install.plan(opts))
    removed = install.uninstall(opts)
    assert removed
    ag_dir = tmp_path / doctor.ANTIGRAVITY_PLUGIN_DIR
    assert not (ag_dir / "plugin.json").exists()
    assert not (ag_dir / "hook.py").exists()
    assert not (ag_dir / "skills" / "droidlock" / "SKILL.md").exists()


def test_antigravity_assets_travel_with_package():
    assert json.loads(printed.antigravity_plugin_manifest())["name"] == "droidlock"
    hooks = json.loads(printed.antigravity_hooks())
    assert "droidlock" in hooks
    assert printed.antigravity_hook().startswith("#!/usr/bin/env python3")


def test_install_antigravity_dry_run_command(capsys, tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(doctor, "home_directory", lambda: home)
    sdk = tmp_path / "sdk"
    adb = sdk / "platform-tools" / "adb"
    adb.parent.mkdir(parents=True)
    adb.write_text("#!/bin/sh\n")
    adb.chmod(0o755)
    status = main(["admin", "install-antigravity", "--dry-run", "--sdk", str(sdk), "--no-gradle"])
    assert status == 0
    out = capsys.readouterr().out
    assert "would create" in out
    assert not (home / doctor.ANTIGRAVITY_PLUGIN_DIR / "hook.py").exists()


# ---------------------------------------------------------------------------
# Regression tests: aliases, label matching, codex threads, parsers
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("program", "configured", "expected_agent"),
    [
        ("/home/andres/.local/bin/agy", ("antigravity",), "antigravity"),
        ("/home/andres/.local/bin/agy", ("agy",), "antigravity"),
        ("/usr/local/bin/kiro-cli", ("kiro",), "kiro"),
        ("/usr/local/bin/kiro-cli", ("kiro-cli",), "kiro"),
    ],
)
def test_find_holder_canonicalizes_process_aliases(tmp_path, program, configured, expected_agent):
    (tmp_path / ".git").mkdir()
    machine = FakeSystem()
    machine.spawn(AGENT_PID, program=program)
    machine.spawn(SHELL, parent=AGENT_PID)
    env = ENV_A if expected_agent == "antigravity" else {"KIRO_SESSION_ID": "kiro-1"}
    found = find_holder(
        machine.process_table(),
        HolderRules(agents=configured),
        cwd=str(tmp_path),
        env=env,
        pid=SHELL,
    )
    assert found.owner_pid == AGENT_PID
    assert found.agent == expected_agent


def test_guard_allows_antigravity_lease_without_token_when_agy_is_configured(state_dir, system):
    store = Store(state_dir, system)
    _lease(store, system, "emu-1", "emulator-5554", SESSION_A)
    result = check(
        ["-s", "emulator-5554", "shell"],
        load_config(),
        ENV_A,
        system,
    )
    assert result.verdict is None


def test_store_allows_labelled_without_owner_pid_for_session_only_agent(state_dir, system):
    store = Store(state_dir, system)
    holder = Holder(OWNER_A, owner_pid=None, agent="antigravity", session="conv-aaaa-1111")
    store.acquire("emu-1", "emulator", holder)
    assert store.labelled(None, "antigravity-conv-aaaa-1111", SESSION_A) == {}


def test_hook_pick_lease_matches_label_and_ignores_other_labels():
    leases = [
        {"lease_id": "l1", "label": "other-label", "state": "ready"},
        {"lease_id": "l2", "label": "antigravity-conv-1", "state": "ready"},
    ]
    picked = _hook._pick_lease(leases, "antigravity-conv-1")
    assert picked is not None and picked["lease_id"] == "l2"
    assert _hook._pick_lease([{"lease_id": "l1", "label": "other-label", "state": "ready"}], "antigravity-conv-1") is None


def test_shim_detect_session_distinguishes_codex_threads():
    env1 = {"CODEX_SESSION_ID": "ses-shared", "CODEX_THREAD_ID": "thread-1"}
    env2 = {"CODEX_SESSION_ID": "ses-shared", "CODEX_THREAD_ID": "thread-2"}
    assert _shim.detect_session(env1)[1] == "thread-1"
    assert _shim.detect_session(env2)[1] == "thread-2"


def test_hook_parses_multiline_wrappers_and_host_adb():
    assert _hook.is_device_command("cd /app\n./gradlew connectedDebugAndroidTest")
    assert _hook._forbidden_reason("echo ok\nadb kill-server") is not None
    assert _hook._forbidden_reason("timeout -k 5 10 adb kill-server") is not None
    assert _hook._forbidden_reason("env -u FOO adb kill-server") is not None
    assert _hook._forbidden_reason("adb shell echo kill-server") is None
    assert not _hook.is_device_command("adb --help")
    assert not _hook.is_device_command("adb --version")
    assert not _hook.is_device_command("adb")
