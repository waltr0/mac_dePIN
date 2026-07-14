"""Unified command-line entry point: ``python -m depin_popw <command>``.

Commands
--------
* ``selftest`` -- run the reference-verifier and corpus-detector self-test.
* ``measure``  -- run the measurement battery and emit the three tables.

Each command forwards its remaining arguments (e.g. ``--json``) to the
corresponding entry point, so ``python -m depin_popw measure --json`` and the
installed console script ``depin-popw-measure --json`` are equivalent.

Running the package this way (rather than ``python -m depin_popw.harness``) also
avoids the ``runpy`` re-import warning, since ``__init__`` already imports the
submodules as part of the public API.
"""
from __future__ import annotations

import sys
from collections.abc import Sequence

from . import cli, harness

_USAGE = (
    "usage: python -m depin_popw {selftest,measure} [options]\n"
    "\n"
    "  selftest   self-test the three reference verifiers and corpus detectors\n"
    "  measure    run the measurement battery and emit the three tables\n"
    "\n"
    "Pass --help after a command for its options (e.g. `measure --json`).\n"
)


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help"):
        sys.stdout.write(_USAGE)
        return 0
    command, rest = args[0], args[1:]
    if command == "selftest":
        return cli.main(rest)
    if command == "measure":
        return harness.main(rest)
    sys.stderr.write(f"depin_popw: unknown command {command!r}\n\n{_USAGE}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
