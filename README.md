# droidlock

**Multi-agent Android emulator & device lease manager built on [droidlock](https://github.com/Twinsen81/banksman): one Android emulator per agent session, without agents fighting over `adb` or Gradle.**

> **Upstream attribution**: `droidlock` is an unofficial downstream distribution based on [Twinsen81/banksman](https://github.com/Twinsen81/banksman) (Apache-2.0). It is not affiliated with or endorsed by the banksman authors. The upstream project and its Apache-2.0 license are credited in [LICENSE](LICENSE), [NOTICE](NOTICE), and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

[![CI](https://github.com/arodriguezvaz/banksman-opencode/actions/workflows/ci.yml/badge.svg)](https://github.com/arodriguezvaz/banksman-opencode/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)

## Why

Upstream [banksman](https://github.com/Twinsen81/banksman) already supports Claude Code and Codex sessions natively. However, multi-session coding agents like **OpenCode** and **Antigravity** can share a parent server or daemon process across conversations, and developers often use several coding agents on the same machine.

`droidlock` extends droidlock with:
- **Session-level isolation** for OpenCode, Antigravity, and other coding agents.
- A **universal `adb` shim** (`~/.local/bin/adb`) that automatically acquires/adopts the session's lease.
- **Native plugins & hooks** for OpenCode and Antigravity (covering `./gradlew` device tasks, Maestro, Flutter, React Native, Expo, and automatic lease release on turn end).
- **Agent skills (`SKILL.md`)** for 12 popular coding agents.
- An **interactive installer** that auto-detects which agents you have installed and lets you pick which ones to configure.

## Supported Agents

| Agent | Auto-detected via | What `droidlock` installs |
|---|---|---|
| **Claude Code** | `~/.claude` / `claude` | `SKILL.md` (uses upstream native `CLAUDE_CODE_SESSION_ID` / `CLAUDE_PID`) |
| **Cursor** | `~/.cursor` / `cursor` | `SKILL.md` + universal `adb` shim |
| **Codex CLI** | `~/.codex` / `codex` | `SKILL.md` (uses upstream native `CODEX_SESSION_ID`) + universal `adb` shim |
| **OpenCode** | `~/.config/opencode` / `opencode` | TypeScript plugin + universal `adb` shim |
| **Hermes Agent** | `~/.hermes` / `hermes` | `SKILL.md` + universal `adb` shim |
| **Gemini CLI** | `~/.gemini` / `gemini` | `SKILL.md` + universal `adb` shim |
| **Antigravity** | `~/.gemini/config` / `agy` | Native plugin (`plugin.json`, `hooks.json`, `hook.py`, `SKILL.md`) + universal `adb` shim |
| **Kiro** | `~/.kiro` / `kiro` | `SKILL.md` + universal `adb` shim |
| **VS Code (Copilot Chat)** | `~/.vscode` / `code` | `SKILL.md` (`~/.copilot/skills/droidlock/SKILL.md`) + universal `adb` shim |
| **GitHub Copilot CLI** | `~/.copilot` / `copilot` | `SKILL.md` + universal `adb` shim |
| **JetBrains IDEs (Copilot)** | `~/.config/JetBrains` / `~/.config/github-copilot` | `SKILL.md` + universal `adb` shim |
| **Pi** | `~/.pi/agent` / `pi` | `SKILL.md` + universal `adb` shim |

See [docs/agents.md](docs/agents.md) for full details per agent.

## Install

Requirements: Linux or macOS, Python 3.11+ (standard library only, zero external dependencies), and the Android SDK (`platform-tools`, `emulator`) with at least one AVD.

```sh
# Interactive installer (detects installed agents and lets you toggle them):
./install.sh

# Non-interactive options:
./install.sh --dry-run                       # preview what would change
./install.sh --yes                           # install for all detected agents
./install.sh --agents opencode,antigravity,pi --yes
./install.sh --agents all --yes
```

Then allow your AVDs and verify the setup from a normal user terminal:

```sh
droidlock admin discover --all --yes          # or ./install.sh --yes --discover
droidlock admin doctor
```

> Run `droidlock admin` from your own terminal: agent hooks/permissions intentionally block agents from running admin commands.

## How it works

```text
Agent session A ── adb ... ────────> universal adb shim ──> droidlock lease + adb guard ──> emulator-5554
                └─ ./gradlew ... ──> plugin / hook ───────> ANDROID_SERIAL + lease ──────> Gradle guard

Agent session B ── adb ... ────────> universal adb shim ──> "held by session A" (refused)
```

- **Lease**: an exclusive, temporary reservation for one AVD (owner, agent, session, serial, expiry).
- **Universal `adb` shim**: detects the active agent session, adopts or acquires a lease, and delegates to the droidlock `adb` wrapper. Outside an agent, it passes through unchanged.
- **Plugins & hooks**: rewrite Gradle / Maestro / Flutter device commands with `DROIDLOCK_LEASE` and `ANDROID_SERIAL`, block `adb emu kill` / `adb kill-server` / `droidlock admin`, and release the lease on idle/stop without stopping the AVD.

## Limits

This is a guardrail, not a sandbox: absolute-path `adb`, Android Studio's own deploy, and tools that talk to the `adb` server directly bypass it. See [docs/limits.md](docs/limits.md).

## Documentation

- [docs/agents.md](docs/agents.md) — supported agents matrix, paths, and per-agent behavior.
- [docs/install.md](docs/install.md) — options, manual setup, upgrades, and uninstall.
- [docs/troubleshooting.md](docs/troubleshooting.md) — “held by”, plugin, Gradle, and lease issues.
- [docs/architecture.md](docs/architecture.md) — components, request flows, and state.
- [docs/opencode.md](docs/opencode.md) — OpenCode-specific details.
- [docs/limits.md](docs/limits.md) — what the guard does not cover.

## Upstream and license

- Upstream: [Twinsen81/banksman](https://github.com/Twinsen81/banksman) (Apache-2.0).
- `droidlock` is licensed under the **Apache License 2.0**. See [LICENSE](LICENSE), [NOTICE](NOTICE), and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

---

## Resumen en español

`droidlock` es una distribución multi-agente **no oficial** basada en [banksman](https://github.com/Twinsen81/banksman) (Apache-2.0). Garantiza un emulador Android exclusivo por sesión de agente sin que varios agentes peleen por `adb` o Gradle.

```sh
./install.sh              # selector interactivo de agentes detectados
./install.sh --yes        # instalar automáticamente para los agentes detectados
droidlock admin discover --all --yes
droidlock admin doctor
```

Soporta **Claude Code, Cursor, Codex CLI, OpenCode, Hermes Agent, Gemini CLI, Antigravity, Kiro, VS Code (Copilot Chat), GitHub Copilot CLI, JetBrains IDEs y Pi**. Es un guardrail, no un sandbox. Licencia Apache-2.0 con atribución a `Twinsen81/banksman`.
