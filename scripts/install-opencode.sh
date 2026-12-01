#!/bin/sh
# Legacy convenience wrapper for the OpenCode integration.
#
# Prefer the universal installer from the repository root:
#     ./install.sh --agents opencode
#
# This file keeps the earlier invocation working from a checkout:
#     ./scripts/install-opencode.sh --dry-run
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
exec "$ROOT/bin/droidlock" admin install --only opencode "$@"
