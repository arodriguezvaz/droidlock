# Troubleshooting

Start with `droidlock admin doctor` and `droidlock status`. The doctor compares every saved file
with what `droidlock` writes and names the command that fixes it; `status` says who holds each
resource and when it can be free.

## "refused: emulator-5554 is held by another holder"

Another agent session holds the AVD. This is the guard working.

- `droidlock status` shows the holder, the agent/session, and the time left.
- `droidlock held` shows the leases of the current session and the refused calls of its process.
- Wait for the other session, ask for another AVD, or (as the operator) `droidlock release --lease
  <id>`.
- Do not run `adb emu kill` or `adb kill-server`: both are blocked, and they break the other
  session.

## `adb devices` says "no device here is yours"

The command ran without a lease. `adb devices` is a host command: it lists devices but grants
nothing. Use a device command (`adb shell`, `adb install`) or acquire one explicitly:

```sh
droidlock acquire --where kind=emulator --start
```

## The doctor warns `adb-path`

The first `adb` on the `PATH` is not the universal `adb` shim, or the shim is not first.

- The shim is `~/.local/bin/adb`; the wrapper that it runs is
  `~/.local/share/droidlock/bin/adb`.
- Put `~/.local/bin` before the SDK's `platform-tools` in `~/.profile` or `~/.bashrc`, then open
  a new shell.
- `droidlock admin install --yes` restores both files. If the doctor reports `agent-shim`, the
  saved shim is missing or differs from this version.

## Gradle says "the device tasks of this build are not checked"

- `~/.gradle/init.d/droidlock-gradle-guard.gradle` or `~/.gradle/droidlock/gradle-guard.gradle` is
  missing or belongs to another version: run `droidlock admin install --yes`.
- Gradle older than 7.4 does not apply the guard. `./gradlew --version` shows the version.
- The guard fails open when `droidlock` cannot start: run `droidlock admin doctor` in the same shell
  that runs the build.

## An agent plugin does not load

- `droidlock admin doctor` reports `agent-shim`, `opencode-plugin`, `opencode-plugin-package`, or
  the Antigravity checks (`antigravity-plugin`, `antigravity-hooks`, `antigravity-hook`,
  `antigravity-skill`) when a saved copy differs from this version.
- For OpenCode: the plugin is discovered from `~/.config/opencode/plugins/droidlock-opencode`.
  Restart the service once after changing plugin files: `opencode service restart`. Reinstall it
  with `droidlock admin install --only opencode --yes`.
- For Antigravity: the plugin lives in `~/.gemini/config/plugins/droidlock/`. Reinstall it with
  `droidlock admin install --only antigravity --yes`.
- The universal `adb` shim does not depend on any plugin: `adb` keeps working even if a plugin
  fails to load. Gradle then needs `droidlock run --where kind=emulator -- ./gradlew ...`.

## The Antigravity hook does not run

- Check that the plugin directory is `~/.gemini/config/plugins/droidlock/` and that
  `hooks.json` and `hook.py` are present and executable.
- Run `droidlock admin doctor` and look for the `antigravity-*` checks.
- Reinstall with `droidlock admin install --only antigravity --yes`, then restart Antigravity.
- The hook denies `droidlock admin`, `adb emu kill`, and `adb kill-server` by design. Run those
  from a normal terminal, not from the agent.

## A lease seems stuck

A lease ends when an agent's release hook fires (e.g., `session.idle` / `session.deleted` / stop
hook), after the idle timeout (20 minutes without a `droidlock` or `adb` call), at the hard cap
(3 hours), or when its owner process is gone for the grace period (5 minutes). The AVD stays
running after a release.

- `droidlock status` shows the deadline of each lease.
- `droidlock release --lease <id>` releases one as the operator; `--all` releases every lease of
  the caller.
- The optional reap job (`droidlock admin reap-agent`) is what applies the timeouts while no
  `droidlock` command runs. Without it, the next `droidlock` command does the same work.

## A new AVD is not offered

Discovery is a human gate. After creating an AVD in Android Studio:

```sh
droidlock admin discover --all --yes
```

## The emulator does not start

- `droidlock status` and `droidlock admin doctor` first.
- The output of the emulator is in `~/.local/state/droidlock/emulator/<AVD>.log`.
- `--sdk` and `--avd-home` tell the installer where they are; `droidlock admin doctor` checks the
  SDK and the emulator program.

## A person and an agent use the same emulator

The guard cannot stop Android Studio's own `adb`. Use a separate AVD for the person, or wait until
`droidlock status` shows the AVD free. See [limits.md](limits.md).

## Where the records are

- `~/.local/state/droidlock/log.jsonl`: append-only history of leases and guard decisions.
- `~/.local/state/droidlock/emulator/`: the emulator log and the record of managed emulators.
- `~/.local/state/droidlock/trace.jsonl`: opt-in, with full command lines; off by default.
- `/tmp/droidlock-<uid>/`: the leases, one JSON file per resource.
