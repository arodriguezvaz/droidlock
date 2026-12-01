# Changelog

All notable changes to **droidlock** are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this
project follows Semantic Versioning.

## [Unreleased]

## [0.3.0] - 2026-12-01

### Added

- **Multi-agent support for any coding agent**:
  - Auto-detection and interactive installer (`./install.sh` / `droidlock admin install`) supporting
    12 popular coding agents: Claude Code, Cursor, Codex CLI, OpenCode, Hermes Agent, Gemini CLI,
    Antigravity, Kiro, VS Code (Copilot Chat), GitHub Copilot CLI, JetBrains IDEs (Copilot), and Pi.
  - Works with any other coding agent via the universal `adb` shim (`~/.local/bin/adb`) and
    `droidlock run`.
  - Native Antigravity plugin (`antigravity-plugin.json`, `antigravity-hooks.json`,
    `antigravity-hook.py`, `SKILL.md`) with session isolation via `ANTIGRAVITY_CONVERSATION_ID`.
  - Agent skills (`SKILL.md`) generated from `src/droidlock/agent-guide.md`.
- OpenCode session identity (`OPENCODE_SESSION_ID`, `OPENCODE=1` / `AI_AGENT=opencode`) and
  TypeScript plugin (`src/droidlock/opencode-plugin.ts`).
- Session-first ownership in the lease store: shared parent daemon/server PIDs no longer expose
  another session's leases.
- Session-aware `adb` and Gradle guards, and session labels in `status` / `held`.
- `droidlock admin doctor` checks the universal `adb` shim, Gradle guard, installed plugins, and
  every saved agent skill.
- Documentation for all supported agents (`docs/agents.md`), installation (`docs/install.md`),
  architecture (`docs/architecture.md`), OpenCode (`docs/opencode.md`), Antigravity
  (`docs/antigravity.md`), troubleshooting (`docs/troubleshooting.md`), and limits
  (`docs/limits.md`).

### Changed

- Renamed the project, CLI, package, environment variables, and documentation to **droidlock**.
- The universal `adb` shim is `src/droidlock/agent-adb-shim.py`, and `droidlock admin doctor`
  reports it as `agent-shim`; the old `opencode-adb-shim.py` name was OpenCode-specific.
- Adapter files live inside `src/droidlock/` so wheels, the installer, and `doctor` share a single
  source of truth.

### Fixed

- `guard.events()` carries `Caller.session` so guard events record the session accurately.

## [0.1.0] - 2026-11-11

### Added

- Initial release of `droidlock`: session identity, `adb` shim, Gradle guard, plugin integration,
  configuration example, and setup documentation.
