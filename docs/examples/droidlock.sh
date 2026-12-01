# droidlock.sh: lease a device with droidlock when droidlock is installed, and work as before when
# it is not. Copy this file into your project, and source it from the scripts that use a device:
#
#     . "$(dirname "$0")/droidlock.sh"
#     droidlock_acquire --where form=phone --for "UI tests" --wait 5m || exit
#     status=0
#     droidlock_run ./gradlew connectedCheck || status=$?
#     droidlock_release
#     exit "$status"
#
# POSIX sh. Without droidlock on PATH, droidlock_acquire and droidlock_release do nothing, and
# droidlock_run runs the command as it is. https://github.com/arodriguezvaz/droidlock

# The variables are for the scripts that source this file.
# shellcheck disable=SC2034

# Lease a resource: droidlock acquire with these options, for a request with one part. Sets
# DROIDLOCK_RESOURCE, DROIDLOCK_KIND, DROIDLOCK_LEASE, DROIDLOCK_PREVIOUS (self when the instance is
# as this worktree left it, as far as droidlock knows, otherwise other), and DROIDLOCK_STARTED
# (true when this request started the instance with --start, otherwise false), and
# DROIDLOCK_SERIAL, DROIDLOCK_HANDLE, and DROIDLOCK_ACCOUNTS when the grant has them. When
# DROIDLOCK_LEASE is set already, for example by the caller of the script, acquire keeps a lease
# of that holding that matches. Returns the status of acquire: 4 when every matching resource is
# in use. Without droidlock, returns 0, and sets nothing.
droidlock_acquire() {
    command -v droidlock >/dev/null 2>&1 || return 0
    if [ -n "${DROIDLOCK_LEASE:-}" ]; then
        set -- --lease "$DROIDLOCK_LEASE" "$@"
    fi
    _droidlock_grant=$(droidlock acquire "$@") || return
    DROIDLOCK_SERIAL=
    DROIDLOCK_HANDLE=
    DROIDLOCK_ACCOUNTS=
    DROIDLOCK_PREVIOUS=
    DROIDLOCK_STARTED=
    _droidlock_kept=
    # Every value has only the characters of a resource name, so it needs no quotes.
    while IFS='=' read -r _droidlock_key _droidlock_value; do
        case $_droidlock_key in
            RESOURCE) DROIDLOCK_RESOURCE=$_droidlock_value ;;
            KIND) DROIDLOCK_KIND=$_droidlock_value ;;
            LEASE) DROIDLOCK_LEASE=$_droidlock_value ;;
            SERIAL) DROIDLOCK_SERIAL=$_droidlock_value ;;
            HANDLE) DROIDLOCK_HANDLE=$_droidlock_value ;;
            ACCOUNTS) DROIDLOCK_ACCOUNTS=$_droidlock_value ;;
            KEPT) _droidlock_kept=$_droidlock_value ;;
            PREVIOUS) DROIDLOCK_PREVIOUS=$_droidlock_value ;;
            STARTED) DROIDLOCK_STARTED=$_droidlock_value ;;
        esac
    done <<EOF
$_droidlock_grant
EOF
    # A kept lease stays with the caller, also when it is another lease of the caller's
    # holding, with an id of its own; droidlock_release gives back only a new lease.
    if [ "$_droidlock_kept" != true ]; then
        _droidlock_new=$DROIDLOCK_LEASE
        _droidlock_new_resource=$DROIDLOCK_RESOURCE
    fi
}

# Run a command under the lease: droidlock run registers it with the lease, and stops it when the
# lease is lost. Returns the status of the command, or 3 when the lease was lost. Without
# droidlock, or without a lease, runs the command as it is.
droidlock_run() {
    if [ -n "${DROIDLOCK_LEASE:-}" ] && command -v droidlock >/dev/null 2>&1; then
        droidlock run --lease "$DROIDLOCK_LEASE" --resource "$DROIDLOCK_RESOURCE" -- "$@"
    else
        "$@"
    fi
}

# Give back the new lease that droidlock_acquire got in this script: droidlock release with these
# options, such as --end, which also ends an emulator that droidlock started. Without droidlock, or
# when acquire kept a lease of the caller, does nothing.
droidlock_release() {
    if [ -n "${_droidlock_new:-}" ] && command -v droidlock >/dev/null 2>&1; then
        droidlock release --resource "$_droidlock_new_resource" --lease "$_droidlock_new" "$@" >&2 ||
            return
        _droidlock_new=
    fi
}

