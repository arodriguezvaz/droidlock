#!/usr/bin/env python3
"""Antigravity lifecycle hook for droidlock.

Handles:
- PreToolUse (run_command): acquires or adopts a droidlock lease for Android device commands
  and injects DROIDLOCK_LEASE + ANDROID_SERIAL via `overwrite.CommandLine`.
- Stop: releases the conversation's held leases without stopping the AVD.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

DROIDLOCK = os.environ.get("DROIDLOCK_BIN", str(Path.home() / ".local/bin/droidlock"))
HOST_ADB_COMMANDS = {
    "devices",
    "version",
    "help",
    "--help",
    "start-server",
    "wait-for-device",
    "get-state",
}
GRADLE_DEVICE_RE = re.compile(r"\b(?:connected\w*|install\w*|uninstall\w*)\b")
RUNNER_DEVICE_RE = re.compile(r"\b(?:test|record|studio|hierarchy|run|android)\b")


def _agent_env(conversation_id: str) -> dict[str, str]:
    return {
        **os.environ,
        "ANTIGRAVITY_AGENT": "1",
        "AI_AGENT": "antigravity",
        "ANTIGRAVITY_CONVERSATION_ID": conversation_id,
    }


def _run_droidlock(args: list[str], conversation_id: str, cwd: str | None = None, timeout: int = 240) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [DROIDLOCK, *args],
        cwd=cwd or None,
        env=_agent_env(conversation_id),
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def _segments(command: str) -> list[list[str]]:
    return [part.strip().split() for part in re.split(r"&&|\|\||;|\|", command) if part.strip()]


def _program_index(words: list[str]) -> int:
    i = 0
    while i < len(words) and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[i]):
        i += 1
    if i >= len(words):
        return i
    if words[i] == "timeout":
        i += 1
        while i < len(words) and words[i].startswith("-"):
            i += 1
        i += 1
    elif words[i] == "env":
        i += 1
        while i < len(words) and ("=" in words[i] or words[i].startswith("-")):
            i += 1
    return i


def _forbidden_reason(command: str) -> str | None:
    for words in _segments(command):
        start = _program_index(words)
        if start >= len(words):
            continue
        program = words[start].rsplit("/", 1)[-1]
        rest = words[start + 1 :]
        if program == "droidlock" and rest and rest[0] == "admin":
            return "droidlock admin debe ejecutarse desde una terminal del usuario, no desde un agente"
        if program == "adb":
            if "kill-server" in rest or ("emu" in rest and "kill" in rest):
                return "no está permitido apagar el emulador ni el servidor adb desde un agente; usa droidlock status"
    return None


def is_device_command(command: str) -> bool:
    for words in _segments(command):
        start = _program_index(words)
        if start >= len(words):
            continue
        program = words[start].rsplit("/", 1)[-1]
        rest = words[start + 1 :]
        if program == "droidlock":
            continue
        if program == "adb":
            j = 0
            while j < len(rest):
                if rest[j] in ("-s", "-t", "-P", "-H", "-L"):
                    j += 2
                    continue
                if rest[j].startswith("-"):
                    j += 1
                    continue
                break
            subcommand = rest[j] if j < len(rest) else ""
            if subcommand in HOST_ADB_COMMANDS:
                continue
            return True
        joined = " ".join(rest)
        if program in ("gradlew", "gradle") and GRADLE_DEVICE_RE.search(joined):
            return True
        if program in ("maestro", "flutter", "react-native", "expo") and RUNNER_DEVICE_RE.search(joined):
            return True
    return False


def _held_leases(conversation_id: str, cwd: str | None = None) -> list[dict]:
    try:
        res = _run_droidlock(["held", "--json"], conversation_id, cwd=cwd, timeout=15)
    except (OSError, subprocess.TimeoutExpired):
        return []
    if res.returncode != 0:
        return []
    try:
        return list(json.loads(res.stdout).get("leases") or [])
    except (ValueError, AttributeError, TypeError):
        return []


def _ensure_lease(conversation_id: str, cwd: str | None = None) -> dict:
    held = _held_leases(conversation_id, cwd=cwd)
    if held:
        return held[0]
    res = _run_droidlock(
        [
            "acquire",
            "--where", "kind=emulator",
            "--start",
            "--for", f"antigravity:{conversation_id}",
            "--expect", "30m",
            "--wait", "25s",
            "--json",
        ],
        conversation_id,
        cwd=cwd,
        timeout=240,
    )
    if res.returncode != 0:
        detail = (res.stderr or res.stdout or "no pude adquirir el emulador").strip()
        raise RuntimeError(detail)
    parsed = json.loads(res.stdout)
    parts = parsed.get("parts") or []
    if not parts or not parts[0].get("lease_id"):
        raise RuntimeError(f"droidlock no devolvió un lease válido: {res.stdout}")
    return parts[0]


def handle_pre_tool_use(payload: dict) -> dict:
    tool_call = payload.get("toolCall") or {}
    if tool_call.get("name") != "run_command":
        return {"decision": "ask"}
    args = tool_call.get("args") or {}
    command = args.get("CommandLine")
    if not isinstance(command, str) or not command.strip():
        return {"decision": "ask"}
    forbidden = _forbidden_reason(command)
    if forbidden:
        return {"decision": "deny", "reason": forbidden}
    if not is_device_command(command):
        return {"decision": "ask"}
    conversation_id = payload.get("conversationId")
    if not isinstance(conversation_id, str) or not conversation_id:
        return {"decision": "ask"}
    cwd = payload.get("cwd") if isinstance(payload.get("cwd"), str) else None
    try:
        lease = _ensure_lease(conversation_id, cwd=cwd)
    except (RuntimeError, OSError, subprocess.TimeoutExpired, ValueError) as exc:
        return {"decision": "deny", "reason": f"droidlock: {exc}"}
    exports = [f"DROIDLOCK_LEASE={shlex.quote(str(lease['lease_id']))}"]
    serial = lease.get("serial")
    if serial:
        exports.append(f"ANDROID_SERIAL={shlex.quote(str(serial))}")
    return {
        "decision": "ask",
        "overwrite": {
            "CommandLine": f"export {' '.join(exports)}; {command}",
        },
    }


def handle_stop(payload: dict) -> dict:
    conversation_id = payload.get("conversationId")
    if not isinstance(conversation_id, str) or not conversation_id:
        return {}
    cwd = payload.get("cwd") if isinstance(payload.get("cwd"), str) else None
    for lease in _held_leases(conversation_id, cwd=cwd):
        lease_id = lease.get("lease_id")
        if not lease_id:
            continue
        try:
            _run_droidlock(["release", "--lease", str(lease_id)], conversation_id, cwd=cwd, timeout=15)
        except (OSError, subprocess.TimeoutExpired):
            pass
    return {}


def main() -> None:
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        print("{}")
        return
    event = payload.get("hookEventName")
    if event == "PreToolUse":
        response = handle_pre_tool_use(payload)
    elif event == "Stop":
        response = handle_stop(payload)
    else:
        response = {}
    print(json.dumps(response))


if __name__ == "__main__":
    main()
