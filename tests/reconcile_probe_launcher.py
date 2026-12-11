"""Run the reconcile probe over stdio, so the client's reconciliation is checked on a real stdio
transport too, not only the in-process client.

    python -m tests.reconcile_probe_launcher [--tool-discovery dynamic|eager]
"""

from __future__ import annotations

import logging
import sys

from .demo_probe import reconcile_server


def main() -> None:
    logging.basicConfig(level=logging.INFO, stream=sys.stderr)
    mode = "dynamic"
    if "--tool-discovery" in sys.argv:
        mode = sys.argv[sys.argv.index("--tool-discovery") + 1]
    reconcile_server(mode, transport="stdio").run()


if __name__ == "__main__":
    main()
