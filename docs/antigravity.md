# Antigravity integration

`droidlock` includes a native Antigravity plugin that gives each conversation its own lease and
keeps `adb` and Gradle device work inside it. Installation is covered in [install.md](install.md);
this page explains what the adapter does.

## Install

```sh
droidlock admin install --only antigravity --yes
# Legacy equivalent:
droidlock admin install-antigravity --yes
```

The plugin is installed in `~/.gemini/config/plugins/droidlock/`:

| File | Role |
|---|---|
| `plugin.json` | Plugin manifest |
| `hooks.json` | `PreToolUse` and `Stop` hook registration |
| `hook.py` | The hook implementation |
| `skills/droidlock/SKILL.md` | The bundled agent guide |

`droidlock admin doctor` checks all four files. Restart Antigravity after changing them.

## How sessions are isolated

Antigravity runs several conversations, so the process tree alone cannot tell them apart.
`droidlock` uses the conversation id as the session:

- `ANTIGRAVITY_CONVERSATION_ID` is the session variable.
- `ANTIGRAVITY_AGENT=1` or `AI_AGENT=antigravity` identifies the agent when the caller is outside
  the Antigravity process tree, for example a Gradle daemon.
- The lease store keeps session-first ownership, so one conversation never adopts another
  conversation's lease.
- `status`, `held`, and `log` show the short session id.

## Hook flow

### `PreToolUse` (`run_command`)

1. The hook reads the command from `toolCall.args.CommandLine`.
2. It denies `droidlock admin`, `adb emu kill`, and `adb kill-server`.
3. It recognizes device commands:
   - `adb` commands except host commands such as `devices`, `version`, `help`, `start-server`,
     `wait-for-device`, and `get-state`;
   - `gradlew` / `gradle` with `install*`, `uninstall*`, or `connected*`;
   - `maestro`, `flutter`, `react-native`, and `expo` with `test`, `record`, `studio`, `hierarchy`,
     `run`, or `android`.
4. For a device command, it adopts the conversation's current lease or acquires one with
   `droidlock acquire --where kind=emulator --start`.
5. It returns `ask` with `overwrite.CommandLine` set to a command that exports
   `DROIDLOCK_LEASE` and `ANDROID_SERIAL` before the original command. The user still confirms the
   command in Antigravity.

The hook is strict about device commands: if it recognizes one and cannot acquire a lease, it
returns `deny` rather than running an unchecked device command. Commands it does not recognize are
left as `ask`, so Antigravity's normal confirmation still applies.

### `Stop`

The hook releases the conversation's leases without stopping the AVD, so the next conversation can
reuse a warm emulator. Use `droidlock release --end` when you want to stop an emulator that
`droidlock` started.

## Behaviour

- One AVD belongs to one Antigravity conversation at a time.
- `adb shell`, `adb install`, and Gradle `install*` / `uninstall*` / `connected*` acquire the lease
  automatically.
- `adb devices` and other host commands pass through without a lease.
- A second conversation waits in `acquire --wait` and then gets a clear refusal; it never shares
  the AVD.
- `droidlock status` shows `antigravity · <conversation> · worktree · purpose`.

## Known limits

- The plugin only sees commands that go through Antigravity's `run_command` tool. A script that
  calls an absolute-path `adb`, Android Studio, or the adb server directly bypasses the guard.
- The hook covers `kind=emulator`. For physical devices, use `droidlock run` or `droidlock acquire`
  explicitly.
- A plugin loader may cache a failed load. Reinstall with
  `droidlock admin install --only antigravity --yes` and restart Antigravity.
- The guard is a guardrail, not a sandbox. See [limits.md](limits.md) for the full list.
