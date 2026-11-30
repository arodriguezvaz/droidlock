"""The `droidlock` command.

The adb guard runs before every adb call, so `droidlock guard` starts without importing the rest
of the command line, which it does not need.
"""

from __future__ import annotations

import sys


def main() -> int:
    arguments = sys.argv[1:]
    if arguments[:1] == ["guard"]:
        from droidlock import guard

        return guard.main(arguments[1:])
    from droidlock import cli

    return cli.main(arguments)
