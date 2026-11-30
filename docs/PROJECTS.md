# Using droidlock from a project

This guide is for the maintainers of a project whose scripts and agents use devices,
emulators, or other resources that droidlock leases. droidlock decides who may use which
resource. The project keeps its app setup and cleanup in its own scripts. The rules, and an
example configuration for an Android project, are in section 15 of [DESIGN.md](DESIGN.md).

The usual integration leases devices and emulators: the project copies the helper, runs its
device work with `droidlock run`, tests its scripts with the stub, and adds the rules for its
agents. The operator also gives the devices the names that people use for them. That is all
that this guide describes. Other kinds, such as host ports or a mutex,
are optional, and a project adds one only when it needs it. Build slots for Gradle
(DESIGN.md, section 11) are not part of a project's integration: they are an optional setup
of the operator for every Gradle build on the machine. Do not add them to a project unless
its maintainers ask for them. The same is true of the adb guard and its part for Gradle
(DESIGN.md, section 12): a project runs its Gradle device tasks under `droidlock run`, or
with `ANDROID_SERIAL`, and needs nothing else for them.

## Run work under a lease: `droidlock run`

A script that uses a leased resource for some time must notice when its lease is lost, and
stop (DESIGN.md, section 4). `droidlock run` does this for one command:

```sh
droidlock run --lease "$LEASE" --resource "$RESOURCE" -- ./gradlew connectedCheck
```

- The command runs in a process group of its own. droidlock registers the group with the lease
  before the command starts, checks the lease while the command runs, and leaves the lease
  when the group has ended. It checks the lease every 10 seconds, or every quarter of the
  drain timeout or the idle timeout of the lease when that is shorter. Each check also touches
  the lease.
- When the lease is lost, droidlock stops the group: SIGTERM, and SIGKILL to the processes that
  still run after 10 seconds. Then it exits with status 3. The resource is handed on only after
  every process of the group has ended.
- When the command fails, and the lease is lost by then, droidlock also exits with status 3:
  the failure can come from the lost lease, for example when the reaper stopped the group or
  ended the instance.
- Otherwise droidlock exits with the status of the command. When a signal ends the command,
  droidlock ends by the same signal if it is SIGHUP, SIGINT, SIGKILL, SIGPIPE, or SIGTERM, so
  that, for example, a script stops on Ctrl-C. For other signals, it exits with 128 and the
  number of the signal. A command that cannot start gives 127 when the program is not found,
  and 126 otherwise, as in a shell. A command that exits with 3 or 4 by itself looks like a
  lost lease or a busy machine to its caller; droidlock says on standard error when the lease
  was lost.
- When the command ends while processes that it started still run in its group, droidlock
  waits for them, because they can still use the resource. A process that must outlive the
  command, such as an emulator, must not start inside it: start it before `droidlock run`, or
  let droidlock start it with `--start` (see "Emulators that droidlock starts" below).
- droidlock fences only the processes in the group. A daemon that the command uses runs outside
  it, such as the Gradle daemon or the adb server, and so does a process on the device, such
  as a test that instrumentation started. After a lost lease, a build or a test that the
  command cancelled can still act on the device for a short time.
- When droidlock ends first, for example because an agent killed it, the command ends too: the
  group gets SIGTERM, and SIGKILL when the command still runs after 10 seconds. So the command
  never runs without the check of its lease.
- droidlock passes SIGHUP, SIGINT, SIGQUIT, and SIGTERM on to the group. A signal that the
  caller ignores, as `nohup` does, stays ignored, also in the command.
- When droidlock runs in the foreground of a terminal, and its standard input is that terminal,
  the command gets the terminal: it can read input, Ctrl-C reaches it, and Ctrl-Z stops it
  together with the job of droidlock. A program in the same pipeline that reads the terminal,
  such as `less`, waits until the command has ended.
- The command gets `DROIDLOCK_RESOURCE`, `DROIDLOCK_KIND`, and `DROIDLOCK_LEASE` in its
  environment, `DROIDLOCK_ACCOUNTS` when the lease has accounts, `DROIDLOCK_SERIAL` when the
  serial of the instance is known, and `DROIDLOCK_HANDLE` when the lease has the reservation of
  a remote device, so that a script can, for example, extend the reservation with
  `android device remote extend "$DROIDLOCK_HANDLE" ...`. For a remote device whose connection
  ended, for example after `adb kill-server`, droidlock connects the device again before the
  command starts; when the reservation has ended, it fails before the command. Before the command starts, droidlock asks discovery for the
  serial, so the command gets the serial of an emulator that its holder started or restarted
  after the grant. When discovery cannot confirm the serial then, for example because adb
  fails, the command gets no serial. It never takes `DROIDLOCK_SERIAL` from the environment of
  the caller. The command also gets `DROIDLOCK_RESOURCES`, and `DROIDLOCK_SERIALS` when the
  serial is known: the lists of a run under several leases (see "One command on several
  devices" below), here with one value.
- For a kind with an Android preset, the command also gets `ANDROID_SERIAL`, which `adb`
  without `-s` and the connected tests of the Android Gradle plugin use. So a tool that a
  script calls without the serial still acts on the leased device. While the serial is not
  known, for example because the emulator does not run, `ANDROID_SERIAL` is
  `droidlock-serial-unknown`, which no device has: such a tool then fails with "device not
  found" instead of acting on a device that adb chooses, which can be the device of another
  holder. droidlock says so on standard error. For other kinds, the command keeps the
  `ANDROID_SERIAL` of its caller.
- Each argument of the command that is exactly `{serial}` becomes the serial, and each one
  that is exactly `{resource}` becomes the resource, as `find -exec` replaces `{}`. The shell
  of the caller cannot expand `$DROIDLOCK_SERIAL`, because droidlock sets it only for the
  command, so this is the short way to pass it:

  ```sh
  droidlock run --lease "$LEASE" --resource "$RESOURCE" -- ./scripts/ui-tests.sh --device {serial}
  ```

  A part of an argument, such as `--device={serial}`, is not replaced. When the command has
  `{serial}` and the serial is not known, droidlock exits with status 1 before the command
  starts; with `--where`, it gives the lease back. `{resources}` and `{serials}` become the
  same values as lists of one.

With `--where` instead of `--lease`, droidlock leases a resource for the command, and gives it
back after the command. The lease belongs to the run: its owner process is `droidlock run`
itself, so the lease ends with the run, also when something kills the run. `--accounts`,
`--for`, `--expect`, `--wait`, `--issue`, and `--owner-pid` work as for `acquire`. Such a
request has one part; for several resources at the same time, use `acquire` with `--as` and
`--holding`, and run the command with `--holding`, as below. `{resource}` passes the resource that droidlock chose, for
example a port: `droidlock run --where kind=port -- ./server --port {resource}`.

A counted kind with `count = 1` is a mutex for one command at a time, for example for the
creation of an AVD or for `sdkmanager`:

```sh
droidlock run --where kind=sdk --wait 5m --for "create an AVD" -- avdmanager create avd ...
```

### One command on several devices

A test runner that shards one run over several devices uses all of them at once. With
`--holding` and without `--resource`, droidlock runs the command under every held lease of the
holding, also the lease of a port or an account in it. `--resource` can be repeated to choose
some of the leases:

```sh
droidlock acquire --holding shards --as a --where form=phone --as b --where form=phone \
                 --for "sharded UI tests" --wait 5m
droidlock run --holding shards -- ./scripts/sharded-tests.sh --serials {serials}
```

- droidlock registers the group of the command with each lease, checks each one, and stops the
  group when any of them is lost, with status 3, as one `acquire` gets all its resources or
  none. A holding with a lease that is still booting is refused with status 4.
- `{resources}` becomes the resources, and `{serials}` the serials, comma-separated, as
  `DROIDLOCK_ACCOUNTS` lists the accounts. The command gets the same lists in
  `DROIDLOCK_RESOURCES` and `DROIDLOCK_SERIALS`. No resource name and no serial has a comma. The
  order is the order of the resource names, or the order of the `--resource` options when they
  are given. A lease records no part name of its request, so the order does not follow the
  `--as` options.
- `DROIDLOCK_SERIALS` and `{serials}` list only the serials that are known: a port or an account
  has none. When the serial of a device is not known, for example because its emulator does not
  run, a command with `{serials}` does not start, and droidlock names the device; without
  `{serials}`, the command starts, and droidlock says on standard error that `DROIDLOCK_SERIALS`
  does not list the device.
- `DROIDLOCK_RESOURCE`, `DROIDLOCK_KIND`, `DROIDLOCK_SERIAL`, `DROIDLOCK_HANDLE`, and
  `DROIDLOCK_ACCOUNTS` name one lease, so they are not set, and `{serial}` and `{resource}` are
  an error that names `{serials}` and `{resources}`. `DROIDLOCK_LEASE` is the id of one lease of
  the holding: any lease id names its holding, so a script of the project that the command
  starts keeps the holding, and the adb guard lets the command use every device of the holding.
- When the run has several devices of a kind with an Android preset, `ANDROID_SERIAL` is
  `droidlock-serial-unknown`, so that `adb` without `-s`, and the connected tests of the Android
  Gradle plugin, fail instead of choosing one device, which can also be the device of another
  holder. Pass the serials to each tool. With one device and a port or an account,
  `ANDROID_SERIAL` names the device, as under its own lease.
- Under one lease, nothing changes: `run --holding <label> --resource <name>` gives the
  variables and the placeholders of that lease, as `run --lease` does.

## The helper

A project must work the same on a machine without droidlock, so its scripts cannot depend on
a file that droidlock installs. Copy [examples/droidlock.sh](examples/droidlock.sh) into the
project, and source it from the scripts that use a device. It is POSIX `sh`.

| Function | With droidlock | Without droidlock |
|---|---|---|
| `droidlock_acquire [OPTION ...]` | Runs `droidlock acquire` with the options, and sets `DROIDLOCK_RESOURCE`, `DROIDLOCK_KIND`, `DROIDLOCK_LEASE`, `DROIDLOCK_PREVIOUS`, `DROIDLOCK_STARTED`, and `DROIDLOCK_SERIAL`, `DROIDLOCK_HANDLE`, and `DROIDLOCK_ACCOUNTS` when the grant has them. Returns the status of `acquire`, for example 4 when every matching resource is in use. | Returns 0, and sets nothing. |
| `droidlock_run COMMAND [ARGUMENT ...]` | Runs the command with `droidlock run` under the lease. Returns the status of the command, or 3 when the lease was lost. | Runs the command as it is. |
| `droidlock_release [OPTION ...]` | Gives back the new lease that `droidlock_acquire` got in this script, with `droidlock release` and the options, such as `--end`. A lease that `acquire` kept stays with the caller. | Does nothing. |

```sh
#!/bin/sh
. "$(dirname "$0")/droidlock.sh"

droidlock_acquire --where form=phone --for "UI tests" --wait 5m || exit
status=0
droidlock_run ./gradlew connectedCheck || status=$?
droidlock_release
exit "$status"
```

The `|| status=$?` keeps the status of the command and lets the script go on to
`droidlock_release`, also under `set -e`. A script that can end earlier, for example on an
error, gives the lease back in a trap: `trap droidlock_release EXIT`.

A project with a minimum API level adds it to each request, for example
`droidlock_acquire --where form=phone --where 'api>=28' ...`, and says the same in the
instructions for its agents. The operator allows the emulators for every project on the
machine, so an emulator below that level can be free, and a request without the clause can get
it (DESIGN.md, section 15).

A wait should be shorter than the timeout of the shell tool of the agent that runs the
script, so that the agent gets the result in the same call. Claude Code waits 2 minutes for a
command of its Bash tool unless the agent gives a longer timeout, and 10 minutes at most. Then
the command continues in the background, and the tool stops it there after 10 more minutes,
so an example that waits 25 minutes is stopped before its wait ends. Codex returns after about
10 seconds, and the agent reads the output again until the command ends; when the turn ends,
Codex can kill a command that still runs. With `--start`, the boot of an emulator comes after
the wait. A run of tests that takes longer runs in the background of the tool (DESIGN.md,
section 15).

A script that is given a lease keeps it. When `DROIDLOCK_LEASE` is set when the script starts,
for example because an agent runs `DROIDLOCK_LEASE=<id> ./scripts/ui-tests.sh`,
`droidlock_acquire` passes it with `--lease`. When `acquire` keeps a lease of the caller's
holding (`KEPT=true`), also one with another id than the one that the caller gave,
`droidlock_release` does not give it back: the lease stays with the caller, who releases it. A
new lease, also one that joins the caller's holding, the script gives back. Inside
`droidlock run`, `DROIDLOCK_LEASE` names the lease of the run, so a script that the run starts
uses that lease in the same way, and the lease keeps the run as its owner process. So do not
pass `--holding` to `droidlock_acquire`: when `DROIDLOCK_LEASE` is set, the helper adds
`--lease`, and `acquire` refuses the two together.

The helper reads only a grant with one part. A script that needs several resources at the same
time calls `droidlock acquire` with `--as` and `--holding` itself, and runs its command with
`droidlock run --holding` (see "One command on several devices" above). A label names a holding
of the agent process, and the subagents of one session share that process, so a script takes
its label from an argument or from its caller, never a fixed text: two subagents that run the
script at the same time would otherwise share one holding.

## Setup that the device still has

An instance keeps what its last holder set up, such as an installed build or a signed-in
account. droidlock gives a worktree the free instance that it used last first, also when that
instance does not run and another one does. The grant says whether the instance is as the
worktree left it: `PREVIOUS=self` when the last lease of the instance was of the same worktree,
ended with a release on this boot of the machine, and droidlock knows of nothing that changed it
since. In every other case it says `PREVIOUS=other` (DESIGN.md, section 6). Every agent in the
worktree counts as the worktree, also the other subagents of one session: after one of them
released the instance, the next one gets `PREVIOUS=self`, with what the first one left on it.

`self` is not a proof: a person or a program outside droidlock can have used the instance. So the
script still checks quickly, and skips only the full setup:

```sh
droidlock_acquire --where form=phone --start --for "UI tests" --wait 3m || exit
if [ "${DROIDLOCK_PREVIOUS:-}" = self ] && ./scripts/app-is-ready.sh "$DROIDLOCK_SERIAL"; then
    echo "The device has the setup of this worktree."
else
    ./scripts/set-up-device.sh "$DROIDLOCK_SERIAL"
fi
```

Without droidlock, `DROIDLOCK_PREVIOUS` is empty, and the script sets the device up as before. A
release does not lose the setup, so release the lease before a wait for a person: after the
wait, the worktree gets the same instance first, when it is free.

## Emulators that droidlock starts

With `--start`, `acquire` and `run --where` start a granted emulator that does not run, and
grant it when its boot has completed (DESIGN.md, section 8). The project then needs no script
that starts an emulator detached, finds its serial, and waits for the boot, and no lock
between its worktrees: droidlock chooses the console port before the start, so `SERIAL` is
always the serial of this emulator, also when other agents start emulators at the same time.

```sh
droidlock acquire --holding ui-tests --where form=phone --start --for "UI tests" --wait 3m
```

- The options of the emulator, such as `-no-window` or `-no-snapshot-save`, are `start_args`
  of the kind in the configuration of the operator, the same for every caller.
- `acquire` lasts until the boot completes, at most the `boot_timeout` of the kind, after its
  wait. Keep `--wait` and `boot_timeout` together shorter than the time limit of the shell
  tool of the agent, for example `--wait 3m` with a `boot_timeout` of 4 minutes for a limit of
  10 minutes, or run `acquire` in the background of the tool. When the tool stops `acquire`
  during the boot, the lease is void at once: the next command ends the emulator if it still
  runs, and a new request of the same holding starts the boot again. While `acquire` runs in
  the background, a new request of the same holding waits for it.
- An agent can also add `--no-wait`: `acquire` then prints the grant as soon as it has the
  AVD, with `STATE=booting`, and a droidlock process of its own continues the start, which the
  tool of the agent does not stop. `droidlock wait --holding ui-tests --wait 5m` exits with 0
  when the emulator is ready, with 4 while it still boots, and with 3 when the start failed or
  was stopped. A script that needs the device at once has no use for it: it waits in
  `acquire`.
- A release leaves the emulator running, so the next request gets it without a boot. The
  reaper ends an emulator that droidlock started when its lease becomes void, and, with the
  `free_timeout` of the kind, when no lease of its AVD has existed for that time. With the
  `unused_timeout` of the kind, `droidlock reap` also ends an emulator without a lease and
  without input for that time, when droidlock started it, or when the agent that started it,
  for example in a script of the project, has ended. So a script uses `--start` also for an
  AVD that ran before.
- A script that does not need the emulator again soon, for example at the end of a run of the
  whole suite, gives it back with `droidlock release --end`, or `droidlock_release --end`:
  droidlock then ends the emulator at once when it started it, after the scripts of the lease,
  and the disk of the AVD keeps the setup for the next `--start` of the worktree. An emulator
  that droidlock did not start keeps running. For a remote device, `--end` removes the
  reservation that droidlock created, so that it costs nothing more.
- The grant says `STARTED=true` when this request started the instance: the emulator that it
  started, or the reservation of a remote device that it created. It says `STARTED=false`
  for an instance that ran already, for a reservation that the start adopted, for a kept
  lease, and without `--start`. A script that ends only what its run started, and leaves an
  instance that ran before to the other holders, uses `--end` only when `STARTED` is `true`:

  ```sh
  if [ "${DROIDLOCK_STARTED:-}" = true ]; then
      droidlock_release --end
  else
      droidlock_release
  fi
  ```
- A preparation of the device that is not an app setup, such as a setting of the system, stays
  in an `on_acquire` hook of the kind. App setup stays in the scripts of the project.

A script that starts the emulator itself, as without `--start`, keeps working: when its lease
ends, droidlock records the emulator that runs, so the next request can get it. But an emulator
that a person or a script starts outside a lease is `unmanaged`, and a request does not get it
(DESIGN.md, section 6). `droidlock status` shows it. An operator who shares such emulators on
purpose sets `unmanaged = "grant"` for the kind. One request gets such an emulator: a request
of the agent process that started it, when droidlock finds that agent, as it finds the agent of
a caller (DESIGN.md, section 9). So a script that starts the emulator first and asks for a
lease after that gets its own emulator, and droidlock does not start a second AVD. `status`
shows the agent in the HOLDER column. Move such a script to `--start` all the same: droidlock
does not end the emulator when the agent ends without a lease.

## Testing the scripts both ways

Test the scripts of the project with droidlock and without it. A test does not need the real
droidlock: [examples/droidlock-stub](examples/droidlock-stub) stands in for it. Copy it into
the tests of the project, and put it on `PATH` as `droidlock`:

- It appends each call to the file that `DROIDLOCK_STUB_LOG` names, one line for each call.
- `acquire` grants the resource `stub-0` with the lease `stub-lease` and the serial
  `stub-serial`, and prints `PREVIOUS=other`, or the value of `DROIDLOCK_STUB_PREVIOUS`, and
  `STARTED=false`, or the value of `DROIDLOCK_STUB_STARTED`. With `--lease`, it keeps that lease
  (`KEPT=true`, `PREVIOUS=self`, `STARTED=false`). With `DROIDLOCK_STUB_STATUS`
  set, for example to 4 for a busy machine, it prints nothing and exits with that status.
- `run` runs the command after `--` as `droidlock run --lease` runs it for a device:
  with `DROIDLOCK_RESOURCE`, `DROIDLOCK_KIND`, and `DROIDLOCK_LEASE`, with `stub-serial` in
  `DROIDLOCK_SERIAL` and `ANDROID_SERIAL`, with the same values in `DROIDLOCK_RESOURCES` and
  `DROIDLOCK_SERIALS`, and with each argument `{serial}`, `{resource}`, `{serials}`, and
  `{resources}` replaced. The resource is `stub-0` unless `--resource` names another, and the
  lease is `stub-lease` unless `--lease` names another, also with `--holding`, so that a script
  that the command starts keeps the lease. Every other command does nothing.

```sh
stub=$(mktemp -d)
cp tests/droidlock-stub "$stub/droidlock"
export DROIDLOCK_STUB_LOG="$stub/calls"

# With droidlock: the script takes a lease, runs its work under it, and gives it back.
PATH="$stub:/usr/bin:/bin" ./scripts/ui-tests.sh
grep -q '^acquire ' "$DROIDLOCK_STUB_LOG"
grep -q '^run --lease stub-lease --resource stub-0 -- ' "$DROIDLOCK_STUB_LOG"
grep -q '^release --resource stub-0 --lease stub-lease' "$DROIDLOCK_STUB_LOG"

# With a busy machine: the script stops, and says why.
DROIDLOCK_STUB_STATUS=4 PATH="$stub:/usr/bin:/bin" ./scripts/ui-tests.sh
test "$?" -eq 4

# Without droidlock: the script works as before.
PATH="/usr/bin:/bin" ./scripts/ui-tests.sh
```

Use a `PATH` that lists only the stub and the system directories, so that a real droidlock on
the machine of a developer does not take the place of the stub, and the test without droidlock
does not find it. The project's other tools, such as `adb`, need stubs of their own.

## Test accounts of a server

The accounts that `--accounts` leases are signed in on a device (DESIGN.md, section 7). The
tests of a project can also sign in to a test server of the project with test accounts that no
device has. droidlock can lease those accounts too, so that two agents never sign in to the
same account at the same time: the operator lists them as the instances of a kind, because a
resource name can have `@` and `+`.

```toml
[kinds.test-account]
instances = ["qa+1@example.test", "qa+2@example.test", "qa+3@example.test"]
```

A run then gets a device and an account in one call, all or nothing:

```sh
droidlock acquire --holding login-tests --as phone --where form=phone \
                 --as account --where kind=test-account --for "login UI tests" --wait 5m
```

`ACCOUNT_RESOURCE` names the account, and the test signs in with it. The names of the
accounts stay in the configuration of the operator, not in droidlock, and their passwords stay
where the project keeps them. `droidlock run --holding login-tests` runs the tests under both
leases, so that they stop when either lease is lost. The run has one device, so
`ANDROID_SERIAL` names it, and `{serials}` is its serial; `{serial}` needs `--resource` with the
device, which runs the tests under the lease of the device alone. `droidlock release --holding
login-tests` gives back both.

## Rules for agents

Agents use droidlock as clients: they acquire, run, touch, check, and release leases. The
commands under `droidlock admin` are for the operator. `droidlock admin discover --all --yes`
widens what agents may use, and `droidlock admin release --force` takes a resource from another
holder. droidlock cannot tell an agent from the operator, because both run as the same user, so
the permission rules of the agent must refuse these commands. The rules below do that.

Some resources cost money for each use, such as the remote devices of the `android-remote`
preset, and droidlock offers them only to a request with `--paid`. The rules below also ask the
user before every `--paid`, so that an agent does not spend money without a yes.

These rules are a guardrail against a careless agent, not a security boundary. They match the
text of a command, so a command that is written in another way, for example with the program
in a variable, is not refused. An agent runs as the same user as the operator, and that user
can change every file of droidlock. When that matters, run the agents under another user
account (SECURITY.md).

### Claude Code

In `~/.claude/settings.json` for every project of the user, or in `.claude/settings.json` of a
project:

```json
{
  "permissions": {
    "deny": [
      "Bash(*droidlock admin*)",
      "Edit(~/.config/droidlock/**)",
      "Edit(~/.local/state/droidlock/**)",
      "Edit(//tmp/droidlock-*/**)"
    ],
    "ask": [
      "Bash(*droidlock acquire*--paid*)",
      "Bash(*droidlock run*--paid*)"
    ]
  }
}
```

A Bash rule matches the text of the command. The leading `*` makes the rule also match
`/usr/local/bin/droidlock admin ...` and `sh -c 'droidlock admin ...'`, which a rule that starts
with `droidlock` does not match. The `ask` rules find `--paid` anywhere in the command, and the
user decides each time. The `Edit` rules keep
Claude Code's file tools, and the file commands that it recognizes in Bash, away from the
configuration and the inventory, from the quarantines and the log, and from the lease files.

### Codex

In `~/.codex/rules/default.rules`, or in `.codex/rules/` of a trusted project:

```python
prefix_rule(
    pattern = [["droidlock", "/opt/homebrew/bin/droidlock", "/usr/local/bin/droidlock"], "admin"],
    decision = "forbidden",
    justification = "droidlock admin is for the operator: it changes what agents may use, or takes a resource from another holder.",
    match = ["droidlock admin discover --all --yes", "droidlock admin release --force --resource emulator-5554"],
    not_match = ["droidlock status", "droidlock run --where kind=sdk -- sdkmanager --list"],
)

prefix_rule(
    pattern = [
        ["droidlock", "/opt/homebrew/bin/droidlock", "/usr/local/bin/droidlock"],
        ["acquire", "run"],
        "--paid",
    ],
    decision = "prompt",
    justification = "--paid gets a device whose use costs money: the user must agree first.",
    match = ["droidlock acquire --paid --where kind=remote --start", "droidlock run --paid --where kind=remote -- ./scripts/check.sh"],
    not_match = ["droidlock acquire --where form=phone"],
)
```

A Codex rule matches the start of the command, and it has no wildcard. So the first element
of the pattern lists each way that the agent can call `droidlock`: add the path of your
installation. A command that runs another command is not refused, for example
`droidlock run --where kind=sdk -- droidlock admin ...` or `env droidlock admin ...`. Codex
splits a simple shell script, such as `cd app && droidlock admin ...`, into its commands before
it applies the rules, but not a script with redirections, substitutions, or variables. Codex applies its rules to the commands that it runs outside its sandbox, and
droidlock must run outside the sandbox anyway, because it reads the process list. Rules are
experimental in Codex. `codex execpolicy check --rules <file> -- droidlock admin discover`
shows what a rule decides for a command. The rule for `--paid` can only match the flag right
after the command name, so the guide for agents below asks them to write it there; a
`--paid` in another place passes without a question.

### The guide for agents

`droidlock agent-guide` prints a guide for agents in the format of a skill. It tells an agent how
to get a device with a label of its own (`--holding`), run work on it, and give it back; what
exit statuses 3 and 4 mean; how the shell tools of Claude Code and Codex limit a command;
and the rules for paid devices and for `droidlock admin`. The guide asks each agent for a label
that names its own task, because the subagents of one session share one agent process, and
two subagents with the same label would share one device (DESIGN.md, section 9). Agents may
run the command, so the text always matches the installed droidlock, and a project does not
copy it. Use it in one of two ways:

- Save it as a skill for every project of the user, and save it again after an upgrade of
  droidlock (`droidlock admin doctor` shows a saved guide that is not the guide of the
  installed droidlock):

  ```sh
  mkdir -p ~/.claude/skills/droidlock ~/.codex/skills/droidlock
  droidlock agent-guide > ~/.claude/skills/droidlock/SKILL.md
  droidlock agent-guide > ~/.codex/skills/droidlock/SKILL.md
  ```

- Or let the agents read it: the text below tells them to run `droidlock agent-guide`.

Then add what is the project's own to the instructions that its agents read, such as
`AGENTS.md` or `CLAUDE.md`, and change the names of the scripts to those of the project:

```markdown
## Shared devices (droidlock)

Other agents on this machine use the same devices and emulators. When `droidlock` is on PATH,
get a device with the droidlock skill. Without the skill, run `droidlock agent-guide` first, and
follow it. Then run the device scripts of this project under your holding, and pass them the
serial: `droidlock run --holding <label> -- ./scripts/ui-tests.sh --device {serial}`.
```

## Names for devices

droidlock names a physical device by its serial number, such as `R5CR1234ABC`, and
`droidlock status` shows the model that the device reports, such as `samsung SM-S926B`. People
name the product: "run the check on the S24+". An agent then has to find out which device that
is, and a guess can take the wrong one. Give each device a tag with the name that people use
for it. An agent finds the tag in the TAGS column of `droidlock status`, and asks for the device
with `--where tag=s24plus`. A tag gives no access.

```sh
droidlock admin tag s24plus=R5CR1234ABC pixel7=33081FDH2000AB
droidlock admin untag pixel7
```

droidlock does not make these names itself. Many devices do not report the name of the
product, and a table of product names in droidlock would be out of date with every new device.
An agent can propose the names from the models, but the rules above refuse `droidlock admin`
for agents, so the agent proposes the command and the operator runs it. For example, give an
agent this task:

```markdown
Run `droidlock status --json`. For each resource of kind `device` with no tags, propose a short
tag from its manufacturer and model: the name that people use for the product, in lowercase
letters, digits, and `-`, for example `s24plus` for samsung SM-S926B. If you do not know the
product of a model, say so, and do not guess. Show me a table of the resource, the model, and
the tag, and the one `droidlock admin tag` command that sets all of them. Do not run it.
```

Check the names, and run the command in your own shell. In Claude Code, type `!` and then the
command. `droidlock admin discover` names the devices that have no tag after each scan. A tag
names the serial number, which stays the same over USB and over Wi-Fi, so the tag of a device
does not change when it moves to Wi-Fi. A new device needs a tag of its own.
