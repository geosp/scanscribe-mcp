"""A throwaway kit server that proves a raised ``ToolError`` and a returned error result are the
same on the wire (task 02/3.2).

FastMCP converts a raised ``ToolError`` into an error result, and the service's shared mapper
*returns* one (a raise cannot carry structured content). Both must reach a client identically in the
dynamic and eager modes: ``isError`` true, the same text, and no ``structuredContent`` when the
result is text-only. Two tools on a minimal ``BaseMCPServer`` show the two construction paths.
"""

from __future__ import annotations

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.tools import ToolResult
from mcp_service_kit import BaseMCPServer, BaseServerConfig, BaseService

RAISES = "raises_tool"
RETURNS = "returns_tool"
TEXT = "the same failure text"
"""Identical in both tools, so only the construction path differs."""


class ParityService(BaseService):
    def initialize(self) -> None:
        pass

    def get_service_name(self) -> str:
        return "error-parity-probe"

    def register_mcp_tools(self, mcp: FastMCP) -> None:
        @mcp.tool(name=RAISES)
        def raises_tool() -> str:
            raise ToolError(TEXT)

        @mcp.tool(name=RETURNS)
        def returns_tool() -> ToolResult:
            return ToolResult(content=TEXT, is_error=True)


class ParityServer(BaseMCPServer):
    @property
    def service_title(self) -> str:
        return "Error parity probe"

    @property
    def service_description(self) -> str:
        return "A throwaway server proving raise and return reach a client identically."

    @property
    def service_version(self) -> str:
        return "0"


def parity_server(mode: str) -> ParityServer:
    return ParityServer(
        BaseServerConfig(  # type: ignore[arg-type]
            transport="stdio",  # type: ignore[arg-type]
            tool_discovery=mode,  # type: ignore[arg-type]
        ),
        ParityService(),
    )
