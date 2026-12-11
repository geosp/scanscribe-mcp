"""The tool-discovery mode the suite runs in (kit 0.4 migration pre-check, task 01/2.1).

The suite runs by default in the kit's `dynamic` mode. `pytest --tool-discovery eager`
flips every server the tests build to `eager` so the whole suite can prove the untyped
0.3→0.4 upgrade behavior-neutral (R10). The mode is a plain module attribute, never an
`MCP_*` environment variable: conftest's autouse `clean_env` deletes those and the test
launchers ignore unknown flags, so the environment is not a usable channel (D5).

The in-process harnesses read `mode` as their default; the subprocess launchers are told
with a `--tool-discovery` flag that `http_helpers.http_process` and `test_stdio.StdioSession`
append from this same value. A single test can override the mode per call by passing
`tool_discovery=` (or the flag) explicitly.
"""

from __future__ import annotations

from typing import Literal

Mode = Literal["dynamic", "eager"]

mode: Mode = "dynamic"
