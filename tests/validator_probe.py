"""A throwaway kit-built server whose one typed tool breaks its own schema (task 01/3.1).

The kit's `OutputValidationMiddleware` is added by `BaseMCPServer.create_mcp_app()`, the same
factory the production server uses, so this throwaway proves the validator is wired into a
kit server the way it is wired into `ScanscribeMCPServer`. Its one tool declares an
`outputSchema` and returns a payload that violates it, so the kit must turn that success into
an error result carrying `error.code == "output_validation_failed"` and the rejected payload
under `error.details.structured_content` — in both discovery modes.

The `structured_content` key is the one R4's reconciliation and `docs/tool-contracts.md` point
clients at to recover the value from a rejected call without retrying blindly.
"""

from __future__ import annotations

from fastmcp import FastMCP
from fastmcp.tools import ToolResult
from mcp_service_kit import BaseMCPServer, BaseServerConfig, BaseService

BROKEN_TOOL = "broken_tool"
"""Not a reserved discovery name, so the validator checks it in either mode."""

BROKEN_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {"n": {"type": "integer"}},
    "required": ["n"],
}

BAD_PAYLOAD = {"n": "not an integer"}
"""A string where the schema demands an integer: a plain success that breaks its schema."""

# The key under `error.details` that carries the rejected payload back to the client.
DETAILS_KEY = "structured_content"


class ProbeService(BaseService):
    """Registers the single tool that ignores the schema it advertises."""

    def initialize(self) -> None:
        pass

    def get_service_name(self) -> str:
        return "validator-probe"

    def register_mcp_tools(self, mcp: FastMCP) -> None:
        @mcp.tool(name=BROKEN_TOOL, output_schema=BROKEN_SCHEMA)
        def broken_tool() -> ToolResult:
            return ToolResult(structured_content=BAD_PAYLOAD)


class ProbeServer(BaseMCPServer):
    """The minimal kit server needed to run that service through the real app factory."""

    @property
    def service_title(self) -> str:
        return "Validator probe"

    @property
    def service_description(self) -> str:
        return "A throwaway server that proves the kit output validator is active."

    @property
    def service_version(self) -> str:
        return "0"


def probe_server(mode: str, *, transport: str = "stdio") -> ProbeServer:
    return ProbeServer(
        BaseServerConfig(  # type: ignore[arg-type]
            transport=transport,  # type: ignore[arg-type]
            tool_discovery=mode,  # type: ignore[arg-type]
        ),
        ProbeService(),
    )
