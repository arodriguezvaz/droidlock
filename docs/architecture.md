# Architecture

`droidlock` is a multi-agent Android emulator and device lease manager. It coordinates leases,
waiting, reaping, the `adb` guard, the Gradle guard, AVD discovery, and configuration/inventory
across any coding agent running on the same machine.

## Components

| Component | Where | Role |
|---|---|---|
| Core engine | `src/droidlock` | Leases, multi-agent session identity, guards, discovery, reaper |
| `droidlock` launcher | `bin/droidlock` | Runs `droidlock` from the checkout, standard library only |
| Installer | `droidlock admin install` | Auto-detects agents and writes shared guards, skills, and plugins |
| Universal `adb` shim | `src/droidlock/agent-adb-shim.py` -> `~/.local/bin/adb` | Detects a recognized agent session, adopts/acquires a lease, then runs the `droidlock` `adb` wrapper |
| `droidlock` `adb` wrapper | generated: `~/.local/share/droidlock/bin/adb` | The guard: permits or refuses an `adb` call |
| Native plugins & hooks | OpenCode (`opencode-plugin.ts`), Antigravity (`antigravity-hook.py`) | Rewrite Gradle/Maestro/Flutter device commands with the lease/serial and release on idle/stop |
| Agent skills | `src/droidlock/agent-guide.md` -> per-agent `SKILL.md` | Teaches the agents that use skills how to use `droidlock`; OpenCode and Antigravity use their plugins |
| Gradle guard | `~/.gradle/init.d` + `~/.gradle/droidlock` | Checks `install*`/`uninstall*`/`connected*` tasks against leases |
| Config & inventory | `~/.config/droidlock/` | Which AVDs agents may use, timeouts, strict mode |

## Request flow

### `adb`

```text
Agent session A
  │  session env var (e.g. OPENCODE_SESSION_ID, ANTIGRAVITY_CONVERSATION_ID, CLAUDE_CODE_SESSION_ID) or process tree
  ▼
universal adb shim (~/.local/bin/adb)
  ├─ droidlock held --json          (adopt a lease already held by session A)
  └─ droidlock acquire --where kind=emulator --start --json   (otherwise)
  ▼
DROIDLOCK_LEASE=... ANDROID_SERIAL=emulator-5554
  ▼
droidlock adb wrapper / guard (~/.local/share/droidlock/bin/adb)
  ├─ lease is session A's → adb runs
  └─ lease is session B's → refused with the holder's name
  ▼
emulator-5554
```

Read-only host commands (`adb devices`, `adb version`, `adb start-server`, …) pass through
without a lease. Destructive commands (`adb emu kill`, `adb kill-server`) are blocked by the shim
and by agent hooks/permissions.

### Gradle & device runners

```text
Agent session A
  │  plugin / hook (OpenCode, Antigravity) or `droidlock run` (any agent)
  ▼
droidlock acquire --where kind=emulator --start --json
  └─ export DROIDLOCK_LEASE=... ANDROID_SERIAL=...
  ▼
./gradlew installDebug / connectedDebugAndroidTest
  ▼
droidlock Gradle guard
  ├─ checks the task graph and the devices of the build
  └─ refuses another holder's AVD before compiling
```

## Lease lifecycle

1. A session asks for a device. The shim, plugin, or `droidlock run` calls
   `droidlock acquire --where kind=emulator`.
2. `droidlock` chooses a free allowed AVD, starts it if needed, waits for boot, and records the
   serial. The lease is held by the session; the owner process is a liveness hint.
3. The guard permits calls while the lease is held and refuses calls on another session's AVD.
4. When the session finishes (or on `session.idle` / `session.deleted` / stop hook), the lease is
   released. The AVD stays running so the next session gets it without a cold boot.
5. If the holder crashes or no release hook runs, the lease expires after the idle timeout
   (20 minutes by default) or the hard cap.

## Multi-agent session identity

`droidlock` identifies a holder by session variable first, then by the nearest agent process:

- Supports native session variables for Claude Code (`CLAUDE_CODE_SESSION_ID`), Codex
  (`CODEX_SESSION_ID`), OpenCode (`OPENCODE_SESSION_ID`), Antigravity
  (`ANTIGRAVITY_CONVERSATION_ID`), Cursor (`CURSOR_SESSION_ID`), Gemini (`GEMINI_SESSION_ID`),
  Hermes (`HERMES_SESSION_ID`), Kiro (`KIRO_SESSION_ID`), and Pi (`PI_SESSION_ID`).
- Uses session-first ownership in `store._mine`, so agents that share a single parent daemon or
  server process across conversations never see or steal another conversation's leases.
- Falls back to process-tree detection for agents without a session variable, such as VS Code,
  GitHub Copilot CLI, or JetBrains IDEs, when their process name is listed under `[holder] agents`.

The universal shim auto-acquires a lease only when it recognizes one of those session variables or
agent environments. Other agents and scripts should use `droidlock run` or `droidlock acquire`.

## Automatic vs manual

`droidlock`'s core contract is "run the command under a lease":

```sh
droidlock run --where kind=emulator -- ./gradlew connectedDebugAndroidTest
```

The adapters make that implicit:

- the universal `adb` shim does it for `adb` when the agent exposes a recognized session;
- native plugins/hooks do it for Gradle, Maestro, and Flutter device tasks and release on idle;
- any other agent can use `droidlock run` for builds and `droidlock run`/`droidlock acquire` for
  device work; the shim still guards `adb` and requires a lease.

## State

- `~/.config/droidlock/config.toml`: configuration, mode 0600.
- `~/.config/droidlock/inventory.toml`: allowed AVDs/devices, mode 0600.
- `/tmp/droidlock-<uid>`: lease store, private to the user.
- `~/.local/state/droidlock/`: log, lease-end record, and quarantines.
- `~/.local/share/droidlock/bin/adb`: generated guard wrapper.
- `~/.local/bin/adb`: universal `adb` shim; delegates to the wrapper.
- Per-agent skill/plugin directories (see [agents.md](agents.md)).

## Security model

The guard is a coordination guardrail, not a sandbox. It protects honest agents and scripts that
go through the configured paths; it cannot stop absolute-path `adb`, Android Studio's own deploy,
a tool that talks to the `adb` server directly, or a user who stops the emulator. See
[limits.md](limits.md).
