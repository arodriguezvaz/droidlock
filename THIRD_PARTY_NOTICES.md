# Third-party notices

## banksman

- Project: banksman — lease shared devices and emulators to parallel coding agents.
- Copyright: Evgenii Plokhov and contributors.
- Source: https://github.com/Twinsen81/banksman
- License: Apache License 2.0. The full text is in [LICENSE](LICENSE).
- Changes in this distribution: renamed to droidlock; added the multi-agent registry and
  installer, session identity for OpenCode/Antigravity and other agents, the universal `adb`
  shim, the OpenCode plugin, the Antigravity plugin and hooks, the agent skills, and the
  multi-agent documentation. The engine (leases, guards, discovery, reaper) comes from
  banksman; the changes are maintained in this repository.

## OpenCode plugin API

- The OpenCode plugin uses the OpenCode V2 plugin API at runtime (`setup` and `ctx.tool.hook`); it
  imports only Node.js built-ins and bundles no third-party package. See the OpenCode project for
  its license.
- The universal `adb` shim and agent plugins use only the Python standard library and Node.js
  built-ins.

## Python standard library

- Python is distributed under the Python Software Foundation License. This project uses the
  standard library only; it does not vendor Python itself.
