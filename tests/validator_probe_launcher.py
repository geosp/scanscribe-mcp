"""Run the throwaway validator probe over stdio, for the stdio half of task 01/3.1.

    python -m tests.validator_probe_launcher [--tool-discovery dynamic|eager]

A test-only process, mirroring how tests/stdio_launcher.py runs the real server over stdio so
the validator can be checked on a real stdio transport and not only the in-process client.
"""

from __future__ import annotations

import logging
import sys

from .validator_probe import probe_server


def main() -> None:
    logging.basicConfig(level=logging.INFO, stream=sys.stderr)
    mode = "dynamic"
    if "--tool-discovery" in sys.argv:
        mode = sys.argv[sys.argv.index("--tool-discovery") + 1]
    probe_server(mode, transport="stdio").run()


if __name__ == "__main__":
    main()
