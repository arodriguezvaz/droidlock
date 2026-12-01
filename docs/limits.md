# Limits

`droidlock` coordinates agents that go through its configured paths. It is not a security boundary
and it does not make an emulator multi-user.

## The guard is a guardrail, not a sandbox

The `adb` guard is a wrapper on `PATH`. These paths bypass it:

- an absolute path to `adb`, such as `/usr/bin/adb` or the SDK's `platform-tools/adb`;
- Android Studio's own deploy and Device Manager, which use bundled `adb`;
- a tool that talks to the `adb` server on `localhost:5037` directly;
- a user or process that stops or wipes the emulator outside `adb`.

Agent hooks and permissions can deny the most common absolute paths and destructive commands, but a
determined process running as the same user can still bypass a wrapper. If you need a hard
boundary, run agents under a separate user account or use a port-level `adb` broker.

## Agents without a recognized session

The universal `adb` shim is installed for every selected agent, but it acquires a lease
automatically only when it recognizes the agent session: OpenCode, Antigravity, Claude Code,
Codex, Gemini, Cursor, Kiro, Pi, or Hermes. For any other agent, run device work under
`droidlock run`, or acquire a lease explicitly with `droidlock acquire`. The shim still delegates
to the guard, but the guard needs a lease before a device command is allowed.

## Android Studio

The shim can adopt an AVD that Android Studio started (`unmanaged = "grant"`), but Android Studio
does not respect the lease. If you use the same AVD in Studio while an agent holds it, you can
still interfere. Use a separate AVD for the human, or wait for `droidlock status` to show it free.
If you need Studio itself to be gated, use a port-level broker such as AdbHarbor; it replaces the
PATH/path-based guard with a broker on port 5037.

## Multiple instances of one AVD

An AVD launched as several emulators with `-read-only` has no single serial that `droidlock` can
assign to a lease. Use separate AVDs for parallel work; `Medium_Phone` and `Pixel_8` are different
resources, two read-only copies of `Medium_Phone` are not.

## New AVDs

`droidlock admin discover` writes an allowlist. A new AVD in Android Studio is not offered until
you run `droidlock admin discover --all --yes` again. This is deliberate: discovery is a human
gate, not an auto-widening policy. A systemd timer or a shell alias can run it periodically if
you create AVDs often.

## Leases expire

A lease is released when an agent's hook fires (such as `session.idle`/`session.deleted` or a stop
hook), or expires after the idle timeout (20 minutes by default) or the hard cap (3 hours). If no
release hook runs, a lease can hold an AVD until the timeout or until you run
`droidlock release --lease <id>`.

## Plugin loading

Agent plugin loaders (such as OpenCode's or Antigravity's) may cache a failed load. The universal
`adb` shim is independent of any plugin, so `adb` stays gated. If Gradle or device automation stops
working, reinstall the plugin and restart the agent:

```sh
droidlock admin install --only opencode --yes    # or --only antigravity
opencode service restart                          # for OpenCode
```

Then check `droidlock status` and `droidlock admin doctor`.

## Beta status

`droidlock` is pre-1.0. Until 1.0.0, commands and file formats can change between minor versions.
Pin the version you install and re-run `droidlock admin doctor` after an upgrade; the doctor names
the generated files to save again.

## Fail-open

The guard fails open when it cannot decide, because a guard that blocks every device is worse
than a short time without protection. If `droidlock` cannot start, the `adb` wrapper runs the saved
`adb` and says the call is not checked. The Gradle guard behaves the same way. The Antigravity hook
is stricter for device commands: if it recognizes one and cannot acquire a lease, it denies it.

## Secrets and personal data

The guard is not a security boundary, but the files it writes are private: the lease store is
`0700`, leases and logs are `0600`, and config/inventory must be `0600`. Do not put tokens or
credentials in `AGENTS.md`, prompts or committed config. Plugin debug output, if enabled, may
include session IDs; keep it out of public logs.
