import { execFile } from "node:child_process"
import { homedir } from "node:os"
import { join } from "node:path"
import { promisify } from "node:util"

const run = promisify(execFile)
const DROIDLOCK = process.env.DROIDLOCK_BIN ?? join(homedir(), ".local/bin/droidlock")

type Lease = { id: string; resource: string; serial?: string }

// The leases held by this plugin instance, one per OpenCode session.
const leases = new Map<string, Lease>()

function environment(sessionID: string) {
  return {
    ...process.env,
    OPENCODE: "1",
    AI_AGENT: "opencode",
    OPENCODE_SESSION_ID: sessionID,
  }
}

async function droidlock(args: string[], sessionID: string, cwd?: string) {
  return run(DROIDLOCK, args, {
    cwd: cwd || process.cwd(),
    env: environment(sessionID),
    timeout: 540_000,
    maxBuffer: 16 * 1024 * 1024,
  })
}

function holdingLabel(sessionID: string): string {
  let raw = `opencode-${sessionID}`.replace(/[^A-Za-z0-9._-]+/g, "-").replace(/^[._-]+|[._-]+$/g, "")
  if (!raw || !/^[A-Za-z0-9]/.test(raw)) raw = `a${raw}`
  return raw.slice(0, 64)
}

async function acquire(sessionID: string, cwd?: string): Promise<Lease> {
  const holding = holdingLabel(sessionID)
  const { stdout } = await droidlock(
    [
      "acquire",
      "--holding", holding,
      "--where", "kind=emulator",
      "--start",
      "--for", `opencode:${sessionID}`,
      "--expect", "30m",
      "--wait", "25s",
      "--json",
    ],
    sessionID,
    cwd,
  )
  const parsed = JSON.parse(stdout)
  const part = parsed?.parts?.[0]
  if (!part?.lease_id) throw new Error(`droidlock no devolvió un lease: ${stdout}`)
  return { id: part.lease_id, resource: part.resource, serial: part.serial ?? undefined }
}

async function held(sessionID: string, cwd?: string): Promise<(Lease & { state?: string; label?: string }) | undefined> {
  const { stdout } = await droidlock(["held", "--json"], sessionID, cwd)
  const parsed = JSON.parse(stdout)
  const list: any[] = parsed?.leases ?? []
  if (!list.length) return undefined
  const holding = holdingLabel(sessionID)
  const matching = list.filter((l) => l?.label === holding)
  const pool = matching.length ? matching : list.filter((l) => l?.label == null)
  if (!pool.length) return undefined
  const lease = pool.find((l) => l?.state === "ready") ?? pool[0]
  if (!lease?.lease_id) return undefined
  return {
    id: lease.lease_id,
    resource: lease.resource,
    serial: lease.serial ?? undefined,
    state: lease.state ?? undefined,
    label: lease.label ?? undefined,
  }
}

async function ensure(sessionID: string, cwd?: string): Promise<Lease> {
  const current = leases.get(sessionID)
  if (current) {
    // The lease may have been released by hand, or the plugin may have been reloaded. Do not
    // inject a stale token: adopt the session's current lease, or acquire a new one.
    const own = await held(sessionID, cwd).catch(() => undefined)
    if (own && own.id === current.id) return current
    leases.delete(sessionID)
  }
  try {
    const lease = await acquire(sessionID, cwd)
    leases.set(sessionID, lease)
    return lease
  } catch (error) {
    // If this session already holds a lease, adopt it instead of asking for a second one.
    const lease = await held(sessionID, cwd).catch(() => undefined)
    if (lease) {
      leases.set(sessionID, lease)
      return lease
    }
    throw error
  }
}

async function release(sessionID: string, force = false) {
  const tracked = leases.get(sessionID)
  const current = await held(sessionID).catch(() => undefined)
  if (!force && current?.state === "booting") return
  const leaseId = current?.id ?? tracked?.id
  leases.delete(sessionID)
  if (!leaseId) return
  try {
    // No --end: the AVD stays running for the next session.
    await droidlock(["release", "--lease", leaseId], sessionID)
  } catch (error) {
    console.error("droidlock-opencode: no pude liberar el lease", error)
  }
}

function segments(command: string): string[][] {
  return command
    .split(/&&|\|\||;|\||\r?\n/)
    .map((part) => part.trim().split(/\s+/).filter(Boolean))
}

function programIndex(words: string[]): number {
  let i = 0
  while (i < words.length && /^[A-Za-z_][A-Za-z0-9_]*=/.test(words[i])) i++
  if (words[i] === "timeout") {
    i++
    while (i < words.length && words[i].startsWith("-")) {
      if (["-k", "-s", "--kill-after", "--signal"].includes(words[i])) i += 2
      else i++
    }
    i++
  } else if (words[i] === "env") {
    i++
    while (i < words.length && (words[i].includes("=") || words[i].startsWith("-"))) {
      if (["-u", "-C", "-S", "--unset", "--chdir"].includes(words[i])) i += 2
      else i++
    }
  }
  return i
}

function adbSubcommand(rest: string[]): [string, number] {
  let j = 0
  while (j < rest.length) {
    if (["--help", "--version"].includes(rest[j])) return [rest[j], j]
    if (["-s", "-t", "-P", "-H", "-L"].includes(rest[j])) {
      j += 2
      continue
    }
    if (rest[j].startsWith("-")) {
      j++
      continue
    }
    return [rest[j], j]
  }
  return ["", rest.length]
}

function isDeviceCommand(command: string): boolean {
  for (const words of segments(command)) {
    const start = programIndex(words)
    const program = (words[start] ?? "").split("/").pop()
    const rest = words.slice(start + 1)
    if (program === "droidlock") continue
    if (program === "adb") {
      const [subcommand] = adbSubcommand(rest)
      if (
        !subcommand ||
        ["devices", "version", "--version", "help", "--help", "start-server", "wait-for-device", "get-state"].includes(
          subcommand,
        )
      ) {
        continue
      }
      return true
    }
    const joined = rest.join(" ")
    if (program === "gradlew" || program === "gradle") {
      if (/\b(?:connected\w*|install\w*|uninstall\w*)\b/.test(joined)) return true
    }
    if (["maestro", "flutter", "react-native", "expo"].includes(program ?? "")) {
      if (/\b(?:test|record|studio|hierarchy|run|android)\b/.test(joined)) return true
    }
  }
  return false
}

function forbiddenReason(command: string): string | undefined {
  for (const words of segments(command)) {
    const start = programIndex(words)
    const program = (words[start] ?? "").split("/").pop()
    const rest = words.slice(start + 1)
    if (program === "droidlock" && rest[0] === "admin") {
      return "droidlock admin debe ejecutarse desde una terminal del usuario, no desde un agente"
    }
    if (program === "adb") {
      const [subcommand, j] = adbSubcommand(rest)
      if (subcommand === "kill-server" || (subcommand === "emu" && rest[j + 1] === "kill")) {
        return "no está permitido apagar el emulador ni el servidor adb desde un agente; usa droidlock status"
      }
    }
  }
  return undefined
}

function quote(value: string): string {
  return `'${value.replace(/'/g, `'\\''`)}'`
}

export default {
  id: "droidlock-opencode",
  async setup(ctx: any) {
    await ctx.tool.hook("execute.before", async (event: any) => {
      const command: string | undefined = event.input?.command
      if (typeof command !== "string") return
      const forbidden = forbiddenReason(command)
      if (forbidden) throw new Error(`droidlock: ${forbidden}`)
      if (!isDeviceCommand(command)) return
      const sessionID: string | undefined = event.sessionID ?? event.input?.sessionID
      if (!sessionID) return
      const lease = await ensure(sessionID, event.input?.cwd)
      const exports = [`DROIDLOCK_LEASE=${quote(lease.id)}`]
      if (lease.serial) exports.push(`ANDROID_SERIAL=${quote(lease.serial)}`)
      event.input.command = `export ${exports.join(" ")}; ${command}`
    })

    const controller = new AbortController()
    void (async () => {
      try {
        for await (const event of ctx.event.subscribe({
          types: ["session.idle", "session.deleted"],
          signal: controller.signal,
        })) {
          const sessionID = event?.data?.sessionID
          if (sessionID) await release(sessionID, event?.type === "session.deleted")
        }
      } catch (error) {
        if (!controller.signal.aborted) console.error("droidlock-opencode: event stream", error)
      }
    })()

    return () => {
      controller.abort()
      for (const sessionID of [...leases.keys()]) void release(sessionID, true)
    }
  },
}
