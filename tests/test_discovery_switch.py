"""The discovery switch reaches every harness the suite builds a client against (task 01/2.1).

Two things are checked, for each of the in-process and subprocess harnesses:
- an explicit `--tool-discovery`/`tool_discovery=` flips the catalog: eager lists the service tools
  directly, dynamic hides them behind the reserved `search_tools`/`call_tool`/`get_instructions`
  interface;
- the *ambient* default (a harness built with no mode at all) lands on the run's mode
  (`discovery.mode`, set from `pytest --tool-discovery`), which is what makes a whole-suite eager
  run real rather than only-the-smoke-test eager (R10): if the conftest→global→harness/launcher
  wiring breaks, an ambient case here fails instead of silently running every harness dynamic.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

import pytest
from fastmcp import Client

from . import discovery
from .http_helpers import TOKEN, http_process, http_server
from .service_helpers import stdio_client
from .test_stdio import StdioSession

SERVICE_TOOL = "start_ocr_job"
RESERVED_TOOL = "search_tools"


def check_catalog(names: Iterable[str], *, eager: bool) -> None:
    """eager shows the service tool and not the discovery one; dynamic the other way."""
    seen = set(names)
    if eager:
        assert SERVICE_TOOL in seen, seen
        assert RESERVED_TOOL not in seen, seen
    else:
        assert RESERVED_TOOL in seen, seen
        assert SERVICE_TOOL not in seen, seen


# --- explicit mode: the switch flips the catalog ---------------------------------------------


@pytest.mark.parametrize("eager", [True, False])
async def test_in_process_stdio(eager: bool) -> None:
    mode = "eager" if eager else "dynamic"
    async with stdio_client(tool_discovery=mode) as client:
        check_catalog([tool.name for tool in await client.list_tools()], eager=eager)


@pytest.mark.parametrize("eager", [True, False])
async def test_in_process_http(eager: bool, tmp_path: Path) -> None:
    mode = "eager" if eager else "dynamic"
    async with http_server(tmp_path, tool_discovery=mode) as server:
        check_catalog([tool.name for tool in await server.mcp.list_tools()], eager=eager)


@pytest.mark.parametrize("eager", [True, False])
async def test_stdio_subprocess(eager: bool) -> None:
    mode = "eager" if eager else "dynamic"
    session = StdioSession("--tool-discovery", mode)
    try:
        session.initialize()
        result = session.request("tools/list", {})
        check_catalog([tool["name"] for tool in result["tools"]], eager=eager)
    finally:
        session.close()


@pytest.mark.parametrize("eager", [True, False])
async def test_http_subprocess(eager: bool, tmp_path: Path) -> None:
    mode = "eager" if eager else "dynamic"
    with http_process(tmp_path, "--tool-discovery", mode) as (_process, base):
        async with Client(f"{base}/mcp", auth=TOKEN) as client:
            check_catalog([tool.name for tool in await client.list_tools()], eager=eager)


# --- ambient default: a no-mode harness lands on the run's mode ------------------------------


async def test_ambient_in_process_stdio() -> None:
    async with stdio_client() as client:
        check_catalog(
            [tool.name for tool in await client.list_tools()],
            eager=discovery.mode == "eager",
        )


async def test_ambient_in_process_http(tmp_path: Path) -> None:
    async with http_server(tmp_path) as server:
        check_catalog(
            [tool.name for tool in await server.mcp.list_tools()],
            eager=discovery.mode == "eager",
        )


async def test_ambient_stdio_subprocess() -> None:
    session = StdioSession()  # no flag: StdioSession appends discovery.mode
    try:
        session.initialize()
        result = session.request("tools/list", {})
        check_catalog(
            [tool["name"] for tool in result["tools"]],
            eager=discovery.mode == "eager",
        )
    finally:
        session.close()


async def test_ambient_http_subprocess(tmp_path: Path) -> None:
    with http_process(tmp_path) as (_process, base):  # no flag: http_process appends mode
        async with Client(f"{base}/mcp", auth=TOKEN) as client:
            check_catalog(
                [tool.name for tool in await client.list_tools()],
                eager=discovery.mode == "eager",
            )
