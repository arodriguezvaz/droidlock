"""Multi-agent registry, auto-detection, and interactive CodeGraph-style selector for droidlock.

Pure Python standard library (zero external dependencies).
"""

from __future__ import annotations

import os
import shutil
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from droidlock.errors import DroidlockError


@dataclass(frozen=True)
class AgentSpec:
    """Definition of a coding agent supported by droidlock."""

    id: str
    label: str
    detect_dirs: tuple[Path, ...]
    detect_bins: tuple[str, ...] = ()
    # Relative path under $HOME for the droidlock SKILL.md, when the agent uses skills.
    skill_path: Path | None = None
    # Whether the agent uses a dedicated plugin (opencode / antigravity) instead of only a skill.
    has_plugin: bool = False
    note: str | None = None


AGENTS: tuple[AgentSpec, ...] = (
    AgentSpec(
        id="claude",
        label="Claude Code",
        detect_dirs=(Path(".claude"),),
        detect_bins=("claude",),
        skill_path=Path(".claude/skills/droidlock/SKILL.md"),
    ),
    AgentSpec(
        id="cursor",
        label="Cursor",
        detect_dirs=(Path(".cursor"),),
        detect_bins=("cursor",),
        skill_path=Path(".cursor/skills/droidlock/SKILL.md"),
    ),
    AgentSpec(
        id="codex",
        label="Codex CLI",
        detect_dirs=(Path(".codex"),),
        detect_bins=("codex",),
        skill_path=Path(".codex/skills/droidlock/SKILL.md"),
    ),
    AgentSpec(
        id="opencode",
        label="OpenCode",
        detect_dirs=(Path(".config/opencode"),),
        detect_bins=("opencode",),
        has_plugin=True,
    ),
    AgentSpec(
        id="hermes",
        label="Hermes Agent",
        detect_dirs=(Path(".hermes"),),
        detect_bins=("hermes",),
        skill_path=Path(".hermes/skills/droidlock/SKILL.md"),
        note="global only",
    ),
    AgentSpec(
        id="gemini",
        label="Gemini CLI",
        detect_dirs=(Path(".gemini"),),
        detect_bins=("gemini",),
        skill_path=Path(".gemini/skills/droidlock/SKILL.md"),
    ),
    AgentSpec(
        id="antigravity",
        label="Antigravity",
        detect_dirs=(Path(".gemini/config"),),
        detect_bins=("agy",),
        has_plugin=True,
        note="global only",
    ),
    AgentSpec(
        id="kiro",
        label="Kiro",
        detect_dirs=(Path(".kiro"),),
        detect_bins=("kiro",),
        skill_path=Path(".kiro/skills/droidlock/SKILL.md"),
    ),
    AgentSpec(
        id="vscode",
        label="VS Code (Copilot Chat)",
        detect_dirs=(Path(".vscode"),),
        detect_bins=("code",),
        skill_path=Path(".copilot/skills/droidlock/SKILL.md"),
    ),
    AgentSpec(
        id="copilot",
        label="GitHub Copilot CLI",
        detect_dirs=(Path(".copilot"),),
        detect_bins=("copilot",),
        skill_path=Path(".copilot/skills/droidlock/SKILL.md"),
        note="global only",
    ),
    AgentSpec(
        id="jetbrains",
        label="JetBrains IDEs (Copilot plugin)",
        detect_dirs=(Path(".config/JetBrains"), Path(".config/github-copilot")),
        skill_path=Path(".copilot/skills/droidlock/SKILL.md"),
        note="global only",
    ),
    AgentSpec(
        id="pi",
        label="Pi",
        detect_dirs=(Path(".pi/agent"), Path(".pi")),
        detect_bins=("pi",),
        skill_path=Path(".pi/agent/skills/droidlock/SKILL.md"),
    ),
)

AGENT_BY_ID: dict[str, AgentSpec] = {agent.id: agent for agent in AGENTS}
AGENT_IDS: tuple[str, ...] = tuple(agent.id for agent in AGENTS)


@dataclass(frozen=True)
class DetectedAgent:
    spec: AgentSpec
    detected: bool


def detect_agents(home: Path, path_env: str | None = None) -> list[DetectedAgent]:
    """Detect which supported agents are installed on this machine."""
    search_path = os.environ.get("PATH", "") if path_env is None else path_env
    results: list[DetectedAgent] = []
    for spec in AGENTS:
        found = any((home / rel).exists() for rel in spec.detect_dirs)
        if not found and spec.detect_bins:
            found = any(shutil.which(binary, path=search_path) is not None for binary in spec.detect_bins)
        results.append(DetectedAgent(spec=spec, detected=found))
    return results


def parse_agent_selection(value: str, detected: Sequence[DetectedAgent]) -> tuple[str, ...]:
    """Parse --agents auto|all|none|a,b,c into a deduplicated tuple of agent ids."""
    raw = value.strip().lower()
    if raw == "auto":
        return tuple(item.spec.id for item in detected if item.detected)
    if raw == "all":
        return AGENT_IDS
    if raw == "none":
        return ()
    chosen: list[str] = []
    for part in raw.split(","):
        name = part.strip()
        if not name:
            continue
        if name not in AGENT_BY_ID:
            valid = ", ".join(AGENT_IDS)
            raise DroidlockError(f"unknown agent {name!r}; choose from: auto, all, none, {valid}")
        if name not in chosen:
            chosen.append(name)
    return tuple(chosen)


def _read_key(fd: int) -> str:
    import select

    ch = os.read(fd, 1)
    if not ch:
        return "EOF"
    if ch == b"\x1b":
        ready, _, _ = select.select([fd], [], [], 0.05)
        if not ready:
            return "ESC"
        nxt = os.read(fd, 2)
        if nxt == b"[A":
            return "UP"
        if nxt == b"[B":
            return "DOWN"
        return "ESC"
    if ch in (b"\r", b"\n"):
        return "ENTER"
    if ch == b" ":
        return "SPACE"
    if ch in (b"\x03", b"q", b"Q"):
        return "QUIT"
    if ch in (b"k", b"K"):
        return "UP"
    if ch in (b"j", b"J"):
        return "DOWN"
    if ch in (b"a", b"A"):
        return "ALL"
    return ""


def select_agents_interactive(detected: Sequence[DetectedAgent]) -> tuple[str, ...]:
    """Show a CodeGraph-style interactive multi-select checklist in a TTY."""
    selected = [item.detected for item in detected]
    cursor = 0
    total = len(detected)

    try:
        import termios
        import tty
    except ImportError:
        return tuple(item.spec.id for item, on in zip(detected, selected) if on)

    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    rendered_lines = 0

    def render() -> None:
        nonlocal rendered_lines
        if rendered_lines:
            sys.stdout.write(f"\x1b[{rendered_lines}A")
        lines = [
            "◆ Which agents should droidlock configure? (↑/↓ move, space toggle, a all, enter confirm)"
        ]
        for idx, item in enumerate(detected):
            box = "◼" if selected[idx] else "◻"
            status = "detected" if item.detected else "not found"
            suffix = f" — {item.spec.note}" if item.spec.note else ""
            pointer = ">" if idx == cursor else " "
            lines.append(f"{pointer} {box} {item.spec.label} ({status}){suffix}")
        for line in lines:
            sys.stdout.write(f"\r\x1b[2K{line}\n")
        sys.stdout.flush()
        rendered_lines = len(lines)

    try:
        tty.setraw(fd)
        render()
        while True:
            key = _read_key(fd)
            if key == "UP":
                cursor = (cursor - 1) % total
            elif key == "DOWN":
                cursor = (cursor + 1) % total
            elif key == "SPACE":
                selected[cursor] = not selected[cursor]
            elif key == "ALL":
                turn_on = not all(selected)
                selected = [turn_on] * total
            elif key == "ENTER":
                break
            elif key in ("QUIT", "ESC", "EOF"):
                raise KeyboardInterrupt
            render()
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
    sys.stdout.write("\n")
    sys.stdout.flush()
    return tuple(item.spec.id for item, on in zip(detected, selected) if on)
