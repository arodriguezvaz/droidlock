#!/usr/bin/env python3
"""Universal agent-aware adb shim.

It detects the calling agent session, gives it a droidlock lease before a device command, then
runs the droidlock adb wrapper so that the guard checks the usual rules. A shell outside a
recognized agent session is passed to the wrapper without acquiring a lease.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

DROIDLOCK = os.environ.get("DROIDLOCK_BIN", str(Path.home() / ".local/bin/droidlock"))
WRAPPER = os.environ.get(
    "DROIDLOCK_ADB_WRAPPER", str(Path.home() / ".local/share/droidlock/bin/adb")
)
HOST_COMMANDS = {
    "devices",
    "version",
    "help",
    "--help",
    "start-server",
    "wait-for-device",
    "get-state",
}
FORBIDDEN = (("emu", "kill"), ("kill-server",))


def subcommand(arguments: list[str]) -> str:
    i = 0
    while i < len(arguments):
        word = arguments[i]
        if word in ("-s", "-t", "-P", "-H", "-L"):
            i += 2
            continue
        if word.startswith("-"):
            i += 1
            continue
        return word
    return ""


def fail(message: str, status: int = 75) -> None:
    print(f"droidlock: {message}", file=sys.stderr)
    raise SystemExit(status)


def run(command: list[str], env: dict[str, str], timeout: int) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def detect_session(env: Mapping[str, str] | None = None) -> tuple[str, str, dict[str, str]] | None:
    """Return (agent, session_id, extra_env) for any supported coding agent, or None."""
    source = os.environ if env is None else env
    opencode_session = source.get("OPENCODE_SESSION_ID")
    if opencode_session:
        return (
            "opencode",
            opencode_session,
            {
                "OPENCODE": "1",
                "AI_AGENT": "opencode",
                "OPENCODE_SESSION_ID": opencode_session,
            },
        )
    antigravity_session = source.get("ANTIGRAVITY_CONVERSATION_ID")
    if antigravity_session and (
        source.get("ANTIGRAVITY_AGENT") == "1" or source.get("AI_AGENT") == "antigravity"
    ):
        return (
            "antigravity",
            antigravity_session,
            {
                "ANTIGRAVITY_AGENT": "1",
                "AI_AGENT": "antigravity",
                "ANTIGRAVITY_CONVERSATION_ID": antigravity_session,
            },
        )
    for agent, var in (
        ("claude", "CLAUDE_CODE_SESSION_ID"),
        ("codex", "CODEX_SESSION_ID"),
        ("gemini", "GEMINI_SESSION_ID"),
        ("cursor", "CURSOR_SESSION_ID"),
        ("kiro", "KIRO_SESSION_ID"),
        ("pi", "PI_SESSION_ID"),
        ("hermes", "HERMES_SESSION_ID"),
    ):
        session = source.get(var)
        if session:
            return (agent, session, {"AI_AGENT": agent, var: session})
    return None


def main() -> None:
    arguments = sys.argv[1:]
    detected = detect_session()
    if detected is None:
        # The user's own terminal, Android Studio, or an older tool: keep the normal path.
        os.execv(WRAPPER, [WRAPPER, *arguments])
    agent, session, agent_env = detected

    command = subcommand(arguments)
    if command in HOST_COMMANDS:
        os.execv(WRAPPER, [WRAPPER, *arguments])
    if any(all(part in arguments for part in forbidden) for forbidden in FORBIDDEN):
        fail("no está permitido apagar el emulador ni el servidor adb desde un agente; usa droidlock status", 1)
    if os.environ.get("DROIDLOCK_LEASE"):
        # The agent plugin/hook already acquired the lease and put its token in the command.
        os.execv(WRAPPER, [WRAPPER, *arguments])

    env = {**os.environ, **agent_env}

    lease = None
    try:
        found = run([DROIDLOCK, "held", "--json"], env, 15)
    except (OSError, subprocess.TimeoutExpired):
        found = None
    if found is not None and found.returncode == 0:
        try:
            leases = json.loads(found.stdout).get("leases") or []
            if leases:
                lease = leases[0]
        except (ValueError, AttributeError):
            lease = None

    if lease is None:
        try:
            acquired = run(
                [
                    DROIDLOCK,
                    "acquire",
                    "--where", "kind=emulator",
                    "--start",
                    "--for", f"{agent}:{session}",
                    "--expect", "30m",
                    "--wait", "25s",
                    "--json",
                ],
                env,
                240,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            fail(f"no pude pedir el emulador: {error}")
        if acquired.returncode != 0:
            message = (acquired.stderr or acquired.stdout or "no pude adquirir el emulador").strip()
            fail(message)
        try:
            lease = json.loads(acquired.stdout)["parts"][0]
        except (ValueError, KeyError, IndexError, TypeError):
            fail("droidlock devolvió una respuesta que no entiendo")

    env["DROIDLOCK_LEASE"] = str(lease["lease_id"])
    serial = lease.get("serial")
    if serial:
        env["ANDROID_SERIAL"] = str(serial)
    os.execve(WRAPPER, [WRAPPER, *arguments], env)


if __name__ == "__main__":
    main()
