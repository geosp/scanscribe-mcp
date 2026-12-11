"""The discovery switch reaches every harness (kit 0.4 migration, task 01/2.1).

Each test starts the same server in `eager` and in `dynamic` and sees the catalog
difference: eager lists the service tools directly, dynamic hides them behind the
reserved `search_tools`/`call_tool`/`get_instructions` interface. This is the smoke
check that the `--tool-discovery` switch actually changes what a client sees, for all
four ways the suite builds a server.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

import pytest
from fastmcp import Client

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
        session.request(
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "discovery-test", "version": "0"},
            },
        )
        session.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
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
