# Troubleshooting

Start with `droidlock admin doctor` and `droidlock status`. The doctor compares every saved file
with what this droidlock writes and names the command that fixes it; `status` says who holds each
resource and when it can be free.

## "refused: emulator-5554 is held by another holder"

Another OpenCode session holds the AVD. This is the guard working.

- `droidlock status` shows the holder, the session and the time left.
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

The first `adb` on the `PATH` is not the OpenCode shim, or the shim is not first.

- The shim is `~/.local/bin/adb`; the wrapper that it runs is
  `~/.local/share/droidlock/bin/adb`.
- Put `~/.local/bin` before the SDK's `platform-tools` in `~/.profile` or `~/.bashrc`, then open
  a new shell.
- `droidlock admin install-opencode --yes` restores both files.

## Gradle says "the device tasks of this build are not checked"

- `~/.gradle/init.d/droidlock-gradle-guard.gradle` or `~/.gradle/droidlock/gradle-guard.gradle` is
  missing or belongs to another version: run `droidlock admin install-opencode --yes`.
- Gradle older than 7.4 does not apply the guard. `./gradlew --version` shows the version.
- The guard fails open when droidlock cannot start: run `droidlock admin doctor` in the same shell
  that runs the build.

## The plugin does not load

- `droidlock admin doctor` reports `opencode-plugin` when the saved copy differs from this version,
  and `opencode-config` when the configuration cannot be read.
- The plugin is discovered from `~/.config/opencode/plugins/droidlock-opencode`; the entry in
  `opencode.jsonc` only pins it explicitly.
- Restart the service once after changing plugin files: `opencode service restart`. Configuration
  changes alone reload without a restart.
- The adb shim does not depend on the plugin: `adb` keeps working when the plugin fails to load.
  Gradle then needs `droidlock run --where kind=emulator -- ./gradlew ...`.

## A lease seems stuck

A lease ends on `session.idle` / `session.deleted` (the plugin releases it), after the idle
timeout (20 minutes without a droidlock or adb call), at the hard cap (3 hours), or when its owner
process is gone for the grace period (5 minutes). The AVD stays running after a release.

- `droidlock status` shows the deadline of each lease.
- `droidlock release --lease <id>` releases one as the operator; `--all` releases every lease of
  the caller.
- The optional reap job (`droidlock admin reap-agent`) is what applies the timeouts while no
  droidlock command runs. Without it, the next `droidlock` command does the same work.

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

The guard cannot stop Android Studio's own adb. Use a separate AVD for the person, or wait until
`droidlock status` shows the AVD free. See [limits.md](limits.md).

## Where the records are

- `~/.local/state/droidlock/log.jsonl`: append-only history of leases and guard decisions.
- `~/.local/state/droidlock/emulator/`: the emulator log and the record of managed emulators.
- `~/.local/state/droidlock/trace.jsonl`: opt-in, with full command lines; off by default.
- `/tmp/droidlock-<uid>/`: the leases, one JSON file per resource.
