# Supported Agents (`droidlock`)

`droidlock` builds on [Twinsen81/banksman](https://github.com/Twinsen81/banksman) to coordinate shared Android emulators and devices across 12 coding agents.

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
droidlock admin install --agents all --yes                  # all 12 agents
droidlock admin install --agents antigravity,opencode,pi --yes
```

Legacy single-agent commands remain available:
- `droidlock admin install-opencode`
- `droidlock admin install-antigravity`

## Per-Agent Details

| ID | Agent | Detection | Installed files | Session variable |
|---|---|---|---|---|
| `claude` | Claude Code | `~/.claude` or `claude` | `~/.claude/skills/droidlock/SKILL.md` | `CLAUDE_CODE_SESSION_ID` (native upstream) |
| `cursor` | Cursor | `~/.cursor` or `cursor` | `~/.cursor/skills/droidlock/SKILL.md` | `CURSOR_SESSION_ID` / process |
| `codex` | Codex CLI | `~/.codex` or `codex` | `~/.codex/skills/droidlock/SKILL.md` | `CODEX_SESSION_ID` (native upstream) |
| `opencode` | OpenCode | `~/.config/opencode` or `opencode` | `~/.config/opencode/plugins/droidlock-opencode/{index.ts,package.json}` | `OPENCODE_SESSION_ID` |
| `hermes` | Hermes Agent | `~/.hermes` or `hermes` | `~/.hermes/skills/droidlock/SKILL.md` | `HERMES_SESSION_ID` / process |
| `gemini` | Gemini CLI | `~/.gemini` or `gemini` | `~/.gemini/skills/droidlock/SKILL.md` | `GEMINI_SESSION_ID` / process |
| `antigravity` | Antigravity | `~/.gemini/config` or `agy` | `~/.gemini/config/plugins/droidlock/{plugin.json,hooks.json,hook.py,skills/droidlock/SKILL.md}` | `ANTIGRAVITY_CONVERSATION_ID` |
| `kiro` | Kiro | `~/.kiro` or `kiro` | `~/.kiro/skills/droidlock/SKILL.md` | `KIRO_SESSION_ID` / process |
| `vscode` | VS Code (Copilot Chat) | `~/.vscode` or `code` | `~/.copilot/skills/droidlock/SKILL.md` | process |
| `copilot` | GitHub Copilot CLI | `~/.copilot` or `copilot` | `~/.copilot/skills/droidlock/SKILL.md` | process |
| `jetbrains` | JetBrains IDEs (Copilot) | `~/.config/JetBrains` or `~/.config/github-copilot` | `~/.copilot/skills/droidlock/SKILL.md` | process |
| `pi` | Pi | `~/.pi/agent`, `~/.pi` or `pi` | `~/.pi/agent/skills/droidlock/SKILL.md` | `PI_SESSION_ID` / process |

All agents share:
- `~/.local/share/droidlock/bin/adb` (droidlock `adb` guard wrapper)
- `~/.local/bin/adb` (universal `adb` shim)
- `~/.gradle/init.d/droidlock-gradle-guard.gradle` and `~/.gradle/droidlock/gradle-guard.gradle`
- `~/.config/droidlock/config.toml` (never overwritten unless `--overwrite-config` is passed)
