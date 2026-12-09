"""JSON results and their schema on a Docling server (JSON plan, phase 01).

R1-R14, with fake engines only: nothing here imports PyTorch, Transformers or docling-core.
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from fastmcp import Client
from mcp_types import TextResourceContents

from scanscribe_mcp.ocr_service import SCHEMA_URI

from .fakes import FakeDocumentEngineFactory
from .service_helpers import stdio_client


async def served_schema(client: Client[Any]) -> dict[str, Any]:
    """The schema as a client reads it from the server's resource."""
    contents = await client.read_resource(SCHEMA_URI)
    assert len(contents) == 1 and isinstance(contents[0], TextResourceContents)
    schema: dict[str, Any] = json.loads(contents[0].text)
    return schema


# --- the schema resource (task 1.1; D4, R10) ---------------------------------------------------


async def test_a_docling_server_serves_the_schema() -> None:
    async with stdio_client(FakeDocumentEngineFactory(), engine="docling") as client:
        listed = {str(r.uri): r for r in await client.list_resources()}
        schema = await served_schema(client)
    assert listed[SCHEMA_URI].mime_type == "application/schema+json"
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert schema["properties"]["schema_version"] == {"const": 1}


async def test_a_paddle_server_has_no_schema() -> None:
    async with stdio_client() as client:
        assert SCHEMA_URI not in {str(r.uri) for r in await client.list_resources()}
        with pytest.raises(Exception, match="Unknown resource|not found"):
            await client.read_resource(SCHEMA_URI)
