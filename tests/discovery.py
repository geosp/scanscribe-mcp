"""The tool-discovery mode the suite runs in (kit 0.4 migration pre-check, task 01/2.1).

The suite runs by default in the kit's `dynamic` mode. `pytest --tool-discovery eager` flips
every server the tests build and serve to a client to `eager`, so the whole suite can prove the
untyped 0.3→0.4 upgrade behavior-neutral (R10). The mode is a plain module attribute, never an
`MCP_*` environment variable: conftest's autouse `clean_env` deletes those and the test
launchers ignore unknown flags, so the environment is not a usable channel (D5).

The in-process harnesses read `mode` as their default; the subprocess launchers are told
with a `--tool-discovery` flag that `http_helpers.http_process` and `test_stdio.StdioSession`
append from this same value. A single test can override the mode per call by passing
`tool_discovery=` (or the flag) explicitly.
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from typing import Literal

Mode = Literal["dynamic", "eager"]

ENV_PREFIXES: tuple[str, ...] = ("MCP_", "SCANSCRIBE_MCP_")

mode: Mode = "dynamic"


def subprocess_env() -> dict[str, str]:
    """A copy of the current environment with this project's config prefixes stripped, so a
    child server can't read a developer's `MCP_*`/`SCANSCRIBE_MCP_*` (the environment is not a
    discovery-mode channel; D5)."""
    return {k: v for k, v in os.environ.items() if not k.startswith(ENV_PREFIXES)}


def parse_mode(argv: Sequence[str], *, default: Mode = "dynamic") -> Mode:
    """The `--tool-discovery` value in `argv`, lowercased and validated; `default` if absent.

    The launchers call `run()` directly, so they parse this themselves instead of relying on
    the kit CLI; validating here means a bad or mixed-case value fails loudly rather than
    silently selecting eager (the config field is assigned, not re-validated)."""
    if "--tool-discovery" not in argv:
        return default
    value = argv[argv.index("--tool-discovery") + 1].lower()
    if value not in ("dynamic", "eager"):
        raise SystemExit(f"--tool-discovery must be 'dynamic' or 'eager', got {value!r}")
    return value  # type: ignore[return-value]
