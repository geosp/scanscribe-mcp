"""Read a client's instructions and tool descriptions in either discovery mode (task 01/2.1).

The detailed instructions and the per-tool descriptions are the same text whatever the mode:
only how a client reaches them differs. Dynamic hides them behind the `get_instructions` and
`search_tools` tools; eager puts the detailed text in the initialize result and lists every
tool with its description directly. Tests written against these two helpers make the same
engine assertions in both modes.
"""

from __future__ import annotations

from typing import Any

from . import discovery


async def detailed_text(client: Any) -> str:
    """The server's detailed instructions, from the client in the current mode."""
    if discovery.mode == "eager":
        assert client.instructions is not None
        return str(client.instructions)
    result = await client.call_tool("get_instructions", {})
    assert result.structured_content is not None
    return str(result.structured_content["result"])


async def tool_descriptions(client: Any, query: str) -> dict[str, str]:
    """`tool name -> advertised description`, comparable across modes (search in dynamic, the
    tool list in eager). Both branches return just the description so an assertion that holds in
    one mode cannot pass via an input-schema substring that the other mode's oracle lacks."""
    if discovery.mode == "eager":
        return {tool.name: tool.description or "" for tool in await client.list_tools()}
    result = await client.call_tool("search_tools", {"query": query})
    assert result.structured_content is not None
    return {
        hit["name"]: str(hit.get("description", "")) for hit in result.structured_content["result"]
    }
