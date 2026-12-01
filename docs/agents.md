# Supported Agents (`droidlock`)

`droidlock` coordinates shared Android emulators and devices across parallel sessions and different coding agents. It ships with built-in auto-detection and dedicated integrations for 12 popular coding agents, plus a universal `adb` shim and CLI (`droidlock run`) that work with any other agent or automation tool.

The 12 integrations use three mechanisms:

- **10 agents get a `SKILL.md`** that teaches the agent how to use `droidlock`.
- **OpenCode and Antigravity get native plugins**: a TypeScript plugin for OpenCode, and a plugin
  with `PreToolUse` / `Stop` hooks plus a bundled skill for Antigravity.
- **Every selected agent gets the universal `adb` shim**, unless `--no-adb` is passed.

## Interactive & CLI Selection

Running `./install.sh` (or `droidlock admin install`) in a terminal opens an interactive checklist that auto-detects installed agents and pre-selects them:

```text
◆ Which agents should droidlock configure? (↑/↓ move, space toggle, a all, enter confirm)
  ◼ Claude Code (detected)
  ◻ Cursor (not found)
  ◼ Codex CLI (detected)
  ◼ OpenCode (detected)
  ◻ Hermes Agent (not found) — global only
  ◼ Gemini CLI (detected)
  ◼ Antigravity (detected) — global only
  ...
```

You can also select agents non-interactively:

```sh
droidlock admin install --agents auto --yes                 # all detected agents
droidlock admin install --agents all --yes                  # all 12 built-in agents
droidlock admin install --agents antigravity,opencode,pi --yes
```

Legacy single-agent commands remain available:
- `droidlock admin install-opencode`
- `droidlock admin install-antigravity`

## Per-Agent Details

| ID | Agent | Detection | Installed files | Session variable |
|---|---|---|---|---|
| `claude` | Claude Code | `~/.claude` or `claude` | `~/.claude/skills/droidlock/SKILL.md` | `CLAUDE_CODE_SESSION_ID` |
| `cursor` | Cursor | `~/.cursor` or `cursor` | `~/.cursor/skills/droidlock/SKILL.md` | `CURSOR_SESSION_ID` / process |
| `codex` | Codex CLI | `~/.codex` or `codex` | `~/.codex/skills/droidlock/SKILL.md` | `CODEX_SESSION_ID` |
| `opencode` | OpenCode | `~/.config/opencode` or `opencode` | `~/.config/opencode/plugins/droidlock-opencode/{index.ts,package.json}` | `OPENCODE_SESSION_ID` |
| `hermes` | Hermes Agent | `~/.hermes` or `hermes` | `~/.hermes/skills/droidlock/SKILL.md` | `HERMES_SESSION_ID` / process |
| `gemini` | Gemini CLI | `~/.gemini` or `gemini` | `~/.gemini/skills/droidlock/SKILL.md` | `GEMINI_SESSION_ID` / process |
| `antigravity` | Antigravity | `~/.gemini/config` or `agy` | `~/.gemini/config/plugins/droidlock/{plugin.json,hooks.json,hook.py,skills/droidlock/SKILL.md}` | `ANTIGRAVITY_CONVERSATION_ID` |
| `kiro` | Kiro | `~/.kiro` or `kiro` | `~/.kiro/skills/droidlock/SKILL.md` | `KIRO_SESSION_ID` / process |
| `vscode` | VS Code (Copilot Chat) | `~/.vscode` or `code` | `~/.copilot/skills/droidlock/SKILL.md` | process |
| `copilot` | GitHub Copilot CLI | `~/.copilot` or `copilot` | `~/.copilot/skills/droidlock/SKILL.md` | process |
| `jetbrains` | JetBrains IDEs (Copilot) | `~/.config/JetBrains` or `~/.config/github-copilot` | `~/.copilot/skills/droidlock/SKILL.md` | process |
| `pi` | Pi | `~/.pi/agent`, `~/.pi` or `pi` | `~/.pi/agent/skills/droidlock/SKILL.md` | `PI_SESSION_ID` / process |

See [opencode.md](opencode.md) and [antigravity.md](antigravity.md) for the native integrations.

All agents share:
- `~/.local/share/droidlock/bin/adb` (`droidlock` `adb` guard wrapper)
- `~/.local/bin/adb` (universal `adb` shim)
- `~/.gradle/init.d/droidlock-gradle-guard.gradle` and `~/.gradle/droidlock/gradle-guard.gradle`
- `~/.config/droidlock/config.toml` (never overwritten unless `--overwrite-config` is passed)

`droidlock admin doctor` compares every saved skill and plugin with the version that `droidlock`
prints, so a stale integration is reported after an upgrade.

## Using `droidlock` with Any Other Agent

Even if your coding agent is not in the table above, `droidlock` still works:

1. **Universal `adb` shim**: every agent that invokes `adb` from `PATH` goes through `~/.local/bin/adb`. For the sessions it recognizes, the shim acquires or adopts a lease and then enforces the `adb` guard. A session without a recognized variable still goes through the guard wrapper, but it does not acquire a lease automatically; use `droidlock run` or `droidlock acquire` for device work.
2. **Explicit lease wrapping**: any agent, shell, or CI script can run Gradle, Maestro, Flutter, React Native, or `adb` commands under a lease with:
   ```sh
   droidlock run --where kind=emulator -- ./gradlew connectedDebugAndroidTest
   ```
3. **Custom agent recognition**: add your agent's process name under `[holder] agents = [...]` in `~/.config/droidlock/config.toml` so `droidlock` recognizes it in `status`, `held`, and `log`.
4. **Agent instructions**: point your agent's system prompt or rules file to `src/droidlock/agent-guide.md` (the same guide installed as `SKILL.md` for built-in agents).
