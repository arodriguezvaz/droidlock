"""Multi-agent registry, detection, selection, and installation tests for droidlock."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from droidlock import agents, doctor, install, printed
from droidlock.errors import DroidlockError


def _load_shim():
    src = Path(__file__).parent.parent / "src" / "droidlock" / "opencode-adb-shim.py"
    spec = importlib.util.spec_from_file_location("opencode_adb_shim_multi", src)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_shim = _load_shim()


def test_registry_has_all_twelve_agents():
    expected = {
        "claude",
        "cursor",
        "codex",
        "opencode",
        "hermes",
        "gemini",
        "antigravity",
        "kiro",
        "vscode",
        "copilot",
        "jetbrains",
        "pi",
    }
    assert set(agents.AGENT_IDS) == expected


def test_detect_agents_finds_only_present_directories(tmp_path):
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".pi" / "agent").mkdir(parents=True)
    (tmp_path / ".hermes").mkdir()
    found = agents.detect_agents(tmp_path, path_env="")
    detected_ids = {item.spec.id for item in found if item.detected}
    assert detected_ids == {"claude", "pi", "hermes"}


def test_parse_agent_selection_modes(tmp_path):
    (tmp_path / ".cursor").mkdir()
    (tmp_path / ".kiro").mkdir()
    found = agents.detect_agents(tmp_path, path_env="")

    assert set(agents.parse_agent_selection("auto", found)) == {"cursor", "kiro"}
    assert agents.parse_agent_selection("all", found) == agents.AGENT_IDS
    assert agents.parse_agent_selection("none", found) == ()
    assert agents.parse_agent_selection("pi, hermes, pi", found) == ("pi", "hermes")

    with pytest.raises(DroidlockError):
        agents.parse_agent_selection("unknown-agent", found)


def test_multi_agent_install_writes_deduplicated_skills_and_uninstalls(tmp_path):
    config_path = tmp_path / ".config" / "droidlock" / "config.toml"
    opts = install.Options(
        home=tmp_path,
        sdk=tmp_path / "sdk",
        adb="/bin/sh",
        config_path=config_path,
        opencode=True,
        antigravity=True,
        agents=("claude", "pi", "hermes", "vscode", "copilot", "jetbrains", "opencode", "antigravity"),
    )
    plan = install.plan(opts)
    # vscode, copilot, jetbrains share ~/.copilot/skills/droidlock/SKILL.md -> only 1 action
    copilot_skill = tmp_path / ".copilot/skills/droidlock/SKILL.md"
    assert sum(1 for a in plan.actions if a.path == copilot_skill) == 1

    install.apply(plan)
    assert (tmp_path / ".claude/skills/droidlock/SKILL.md").read_text() == printed.agent_guide()
    assert (tmp_path / ".pi/agent/skills/droidlock/SKILL.md").read_text() == printed.agent_guide()
    assert (tmp_path / ".hermes/skills/droidlock/SKILL.md").read_text() == printed.agent_guide()
    assert copilot_skill.read_text() == printed.agent_guide()
    assert (tmp_path / doctor.OPENCODE_PLUGIN_DIR / "index.ts").exists()
    assert (tmp_path / doctor.ANTIGRAVITY_PLUGIN_DIR / "hook.py").exists()

    install.uninstall(opts)
    assert not (tmp_path / ".pi/agent/skills/droidlock/SKILL.md").exists()
    assert not (tmp_path / ".hermes/skills/droidlock/SKILL.md").exists()
    assert not copilot_skill.exists()


@pytest.mark.parametrize(
    ("var", "expected_agent"),
    [
        ("CLAUDE_CODE_SESSION_ID", "claude"),
        ("CODEX_SESSION_ID", "codex"),
        ("GEMINI_SESSION_ID", "gemini"),
        ("CURSOR_SESSION_ID", "cursor"),
        ("KIRO_SESSION_ID", "kiro"),
        ("PI_SESSION_ID", "pi"),
        ("HERMES_SESSION_ID", "hermes"),
    ],
)
def test_universal_shim_detects_all_agent_sessions(var, expected_agent):
    result = _shim.detect_session({var: "sess-123"})
    assert result is not None
    agent, session_id, extra = result
    assert agent == expected_agent
    assert session_id == "sess-123"
    assert extra["AI_AGENT"] == expected_agent
