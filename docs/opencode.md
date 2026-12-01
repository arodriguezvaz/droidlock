# OpenCode integration

`droidlock` includes first-class support for OpenCode sessions alongside its other agent
integrations. Installation is covered in [install.md](install.md) (`./install.sh` or
`droidlock admin install --agents opencode --yes`); this page explains what the OpenCode adapter
does.

## How OpenCode sessions are isolated

OpenCode runs every session under a single `opencode serve` process, so the process tree alone
cannot tell sessions apart. `droidlock` handles this natively:

- `identity.py`: `OPENCODE_SESSION_ID` is a session variable, and `OPENCODE=1` /
  `AI_AGENT=opencode` identify the agent when no `opencode` process is in the caller's tree (for
  example a Gradle daemon).
- `store.py`: when the caller has an OpenCode session, the session is the identity. The shared
  `opencode serve` PID no longer makes leases of other sessions the caller's.
- `guard.py`: the `adb` and Gradle guards compare the session before the process, and guard events
  carry the session.
- `console.py`: `status`, `held` and `log` show a short session id.

## Components

1. **Installer** (`droidlock admin install --only opencode` or legacy
   `droidlock admin install-opencode`): writes the `adb` wrapper, the universal `adb` shim, the
   Gradle guard, the example configuration, and the OpenCode plugin from the copies in the package,
   so `droidlock admin doctor` can check them.
2. **Universal `adb` shim** (`src/droidlock/agent-adb-shim.py` -> `~/.local/bin/adb`): reads
   `OPENCODE_SESSION_ID`, adopts the session's lease with `droidlock held`, or asks for one with
   `droidlock acquire --where kind=emulator --start`, and then runs the `droidlock` `adb` wrapper
   so the normal guard applies. Outside a recognized agent session it delegates to the wrapper
   without acquiring a lease.
3. **Plugin** (`src/droidlock/opencode-plugin.ts`): OpenCode's shell hook does not receive the
   session id, so the plugin uses `tool.execute.before`, which does, and rewrites Gradle device
   commands with `DROIDLOCK_LEASE` and `ANDROID_SERIAL`. It releases the session's lease on
   `session.idle` and `session.deleted` without stopping the AVD.

The shim and the plugin are independent: if the plugin is disabled or failed to load, `adb` still
works through the shim; the plugin covers `./gradlew ...` device tasks.

## Behaviour

- One AVD belongs to one session at a time.
- `adb shell`, `adb install`, Gradle `install*` / `uninstall*` / `connected*` acquire the lease
  automatically.
- `adb devices` and other host commands pass without a lease; `adb devices` also says on standard
  error which devices the session holds.
- A second session waits in `acquire --wait` and then gets a clear refusal. It never shares the
  AVD.
- `release` leaves the AVD running; `release --end` stops it.
- `droidlock status` shows `opencode · ses_… · worktree · purpose`.

## Known limits

The guard is a guardrail, not a sandbox. Android Studio's own `adb`, an absolute-path `adb`, and a
tool that talks to the `adb` server directly bypass it. `-read-only` multi-instance AVDs have no
single serial; a new AVD needs another `droidlock admin discover`. The full list is in
[limits.md](limits.md).
