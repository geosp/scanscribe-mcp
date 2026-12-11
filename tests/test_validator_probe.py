"""The kit's output validator is active on a kit-built server (task 01/3.1; D5).

A throwaway kit server runs one tool whose success payload breaks its advertised `outputSchema`.
On both transports and in both discovery modes the kit's `OutputValidationMiddleware` must
replace that success with an error result — `isError` carrying `error.code ==
"output_validation_failed"` and the rejected payload under `error.details.structured_content`.
That key is what R4's reconciliation and `docs/tool-contracts.md` point a client at, so a call
rejected for its shape is reconciled from the payload the server already produced, never
retried blindly.
"""

from __future__ import annotations

import os
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import pytest
from fastmcp import Client
from fastmcp.client.transports.stdio import StdioTransport

from .validator_probe import BAD_PAYLOAD, BROKEN_TOOL, DETAILS_KEY, probe_server

MODES = ["eager", "dynamic"]


@asynccontextmanager
async def in_memory_client(mode: str) -> AsyncIterator[Client[Any]]:
    async with Client(probe_server(mode).create_mcp_app()) as client:
        yield client


@asynccontextmanager
async def stdio_client(mode: str) -> AsyncIterator[Client[Any]]:
    root = Path(__file__).resolve().parent.parent
    env = {k: v for k, v in os.environ.items() if not k.startswith(("MCP_", "SCANSCRIBE_MCP_"))}
    transport = StdioTransport(
        sys.executable,
        ["-m", "tests.validator_probe_launcher", "--tool-discovery", mode],
        env=env,
        cwd=str(root),
        keep_alive=False,
    )
    async with Client(transport) as client:
        yield client


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize(
    "connect",
    [pytest.param(in_memory_client, id="in-memory"), pytest.param(stdio_client, id="stdio")],
)
async def test_a_broken_typed_result_becomes_a_coded_error(connect, mode: str) -> None:
    async with connect(mode) as client:
        result = await client.call_tool(BROKEN_TOOL, {}, raise_on_error=False)

    assert result.is_error, "the validator let a schema-breaking success through"
    error = result.structured_content["error"]
    assert error["code"] == "output_validation_failed"
    # The exact details key that carries the rejected payload back to the client.
    assert DETAILS_KEY in error["details"]
    assert error["details"][DETAILS_KEY] == BAD_PAYLOAD
