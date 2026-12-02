# Install

## Requirements

- Linux or macOS.
- Python 3.11 or newer. No `pip`, `venv`, `uv` or npm is needed: the package uses only the
  standard library.
- The Android SDK with `platform-tools` and `emulator`, and at least one AVD.
- Optional: OpenCode 2.2+ if you use the OpenCode plugin, or Antigravity if you use the Antigravity
  plugin.

## Quick start

From a checkout:

```sh
./install.sh               # interactive checklist of detected agents
./install.sh --dry-run     # show every file it would write, and write nothing
./install.sh --yes         # install for all detected agents without questions
./install.sh --agents opencode,antigravity,pi --yes
./install.sh --agents all --yes
```

Without a checkout:

```sh
curl -fsSL https://raw.githubusercontent.com/arodriguezvaz/droidlock/main/install.sh | sh
```

`install.sh` downloads the source to `~/.local/share/droidlock` when it does not run from a
checkout, links `~/.local/bin/droidlock`, and runs `droidlock admin install`. Pin a release with
`DROIDLOCK_REF=v0.3.0`; change the install directory with `DROIDLOCK_HOME`.

The command writes the shared core files plus the selected per-agent integrations:

| File | Content |
|---|---|
| `~/.local/share/droidlock/bin/adb` | `droidlock`'s `adb` wrapper: the guard |
| `~/.local/bin/adb` | universal `adb` shim, which acquires/adopts the session's lease first |
| `~/.gradle/init.d/droidlock-gradle-guard.gradle` | Gradle init script |
| `~/.gradle/droidlock/gradle-guard.gradle` | the part that checks device tasks |
| `~/.config/droidlock/config.toml` | the example configuration, only when it does not exist |
| Per-agent files | `SKILL.md` and/or native plugins for each selected agent (see [agents.md](agents.md)) |

Every file is compared first: an identical file is left alone, a different file is replaced with a
backup beside it (`*.bak-YYYYmmdd-HHMMSS`), and the configuration is never replaced unless you
pass `--overwrite-config`.

### Options

| Option | Effect |
|---|---|
| `--agents LIST` | comma-separated agent IDs, `auto` (detected), `all` (all 12 built-in agents), or `none` |
| `--only AGENT` | install only one native integration: `opencode` or `antigravity` |
| `--dry-run` | show the plan and write nothing |
| `--yes` | apply without asking; required when stdin is not a terminal |
| `--sdk PATH` | the Android SDK, when it is not `~/Android/Sdk` |
| `--avd-home PATH` | the AVD directory, when it is not `~/.android/avd` |
| `--adb PATH` | the `adb` that the wrapper runs, when it is not the `adb` of the SDK |
| `--no-adb` | skip the two `adb` files |
| `--no-gradle` | skip the Gradle guard |
| `--no-plugin` | skip agent plugins and skills |
| `--no-config` | skip the example configuration |
| `--overwrite-config` | replace an existing configuration with the example, after a backup |
| `--write-config` | add the OpenCode plugin to the `plugins` array of `opencode.jsonc`, after a backup |
| `--discover` | allow every discovered instance and account (`admin discover --all --yes`) |
| `--uninstall` | remove the files that the installer writes; keep config, inventory and leases |

The installer finishes with `droidlock admin doctor`, so its output already says what is missing.
The doctor checks the core files, the universal `adb` shim, the Gradle guard, the installed
OpenCode/Antigravity plugin files, and every saved agent skill.

## Agent permissions

Keep operator commands and raw `adb` paths away from agents. For agents that support shell
permission rules (such as OpenCode's `~/.config/opencode/opencode.jsonc`), deny direct access to
raw `adb`, `emulator`, and `droidlock admin`:

```jsonc
{
  "permissions": [
    { "action": "shell", "resource": "*Sdk/emulator/emulator*", "effect": "deny" },
    { "action": "shell", "resource": "*emulator -avd*", "effect": "deny" },
    { "action": "shell", "resource": "*Sdk/platform-tools/adb*", "effect": "deny" },
    { "action": "shell", "resource": "/usr/bin/adb*", "effect": "deny" },
    { "action": "shell", "resource": "*adb*emu kill*", "effect": "deny" },
    { "action": "shell", "resource": "*adb kill-server*", "effect": "deny" },
    { "action": "shell", "resource": "*droidlock admin*", "effect": "deny" },
    { "action": "shell", "resource": "*droidlock release --all*", "effect": "deny" },
    { "action": "shell", "resource": "*droidlock release --force*", "effect": "deny" }
  ],
}
```

`droidlock admin` is operator-only: run it from a normal terminal, not from an agent session.

## Discover and verify

```sh
droidlock admin discover --all --yes    # or: ./install.sh --yes --discover
droidlock admin doctor
droidlock status
```

`admin discover` writes the allowlist of AVDs to `~/.config/droidlock/inventory.toml`. It is a human
gate, not a cache: a new AVD is not offered until discovery runs again.

The example configuration allows every AVD present at discovery time, grants AVDs that Android
Studio started, and enables the strict guard:

```toml
[holder]
agents = ["opencode", "claude", "codex", "antigravity", "cursor", "gemini", "hermes", "kiro", "pi"]

[kinds.emulator]
preset = "android-emulator"
preselect = ["*"]
unmanaged = "grant"
boot_timeout = "8m"
start_args = ["-no-window", "-no-audio", "-no-boot-anim", "-no-snapshot-save", "-gpu", "swiftshader_indirect"]

[guard]
strict = true
```

`[holder] agents` lists the agent process names that `droidlock` recognizes for process-tree
identity. It is not the same as the 12 integration IDs; add your agent's process name when the
agent has no session variable and you want it recognized in `status`, `held`, and `log`.

## Upgrade

```sh
git pull                # or re-run install.sh, which refreshes the copy
./install.sh --yes
droidlock admin doctor
```

The installer replaces the files that `droidlock` manages and keeps a backup of each one that
changed. The doctor names every saved copy that belongs to another version.

## Uninstall

```sh
droidlock admin install --agents all --uninstall --yes
```

This removes the universal `adb` shim, the wrapper, the Gradle guard, and the installed agent
skills/plugins. Without `--agents all`, it removes the files of the agents detected in that shell.
It keeps the configuration, the inventory, and the leases; release leases first with
`droidlock release --all`, and remove `~/.config/droidlock` by hand when it is no longer needed.
Delete the `~/.local/bin/droidlock` symlink if you installed it with `install.sh`.

## Manual path

Every core piece has a command of its own, which the installer uses:

```sh
droidlock admin adb-shim        # print the guard wrapper
droidlock admin gradle-guard    # print the Gradle init script
droidlock admin gradle-guard --part
droidlock agent-guide           # print the agent guide for a custom agent
droidlock admin doctor          # check what is saved
```
