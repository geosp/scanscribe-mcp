"""JSON results and their schema on a Docling server (JSON plan, phase 01).

R1-R14, with fake engines only: nothing here imports PyTorch, Transformers or docling-core.
"""

from __future__ import annotations

import json
import typing
from typing import Any

import jsonschema
import pytest
import scanscribe
from fastmcp import Client
from mcp_types import TextResourceContents
from scanscribe import BBox, Block, BlockKind, DocumentResult, PageResult

from scanscribe_mcp.ocr_service import SCHEMA_URI

from .fakes import FakeDocumentEngineFactory
from .service_helpers import stdio_client


async def served_schema(client: Client[Any]) -> dict[str, Any]:
    """The schema as a client reads it from the server's resource."""
    contents = await client.read_resource(SCHEMA_URI)
    assert len(contents) == 1 and isinstance(contents[0], TextResourceContents)
    schema: dict[str, Any] = json.loads(contents[0].text)
    return schema


def every_kind() -> DocumentResult:
    """A result using every block kind, every field filled and empty, and both page flags."""
    kinds: tuple[BlockKind, ...] = typing.get_args(BlockKind)
    box = BBox(0.1, 0.05, 0.9333, 0.12)
    blocks = [
        Block(kind, f"{kind} text", order, bbox=box if order % 2 else None)
        for order, kind in enumerate(kinds)
    ]
    blocks += [
        Block("heading", "Leveled heading", len(blocks), level=2, bbox=box),
        Block("table", "a b\nc d", len(blocks) + 1, rows=(("a", "b"), ("c", "d")), bbox=box),
        Block("table", "", len(blocks) + 2, rows=()),
        Block("equation", "E = mc^2", len(blocks) + 3),
        Block("paragraph", "Ünïcode — text", len(blocks) + 4),
    ]
    return DocumentResult(
        "fake-docling",
        "fake-revision",
        (
            PageResult(1, blocks=tuple(blocks), markdown="# page"),
            PageResult(2, truncated=True, blocks=(Block("paragraph", "cut", 0),)),
            PageResult(3, decode_error=True),
            PageResult(4),
        ),
    )


def validate(document: str, schema: dict[str, Any]) -> dict[str, Any]:
    """Parse a JSON result and check it against the schema; returns the parsed document."""
    parsed: dict[str, Any] = json.loads(document)
    jsonschema.Draft202012Validator(schema).validate(parsed)
    return parsed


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


# --- the schema pinned to scanscribe's writer (task 1.2; D5, R12) --------------------------


async def test_scanscribes_export_of_every_kind_fits_the_served_schema() -> None:
    async with stdio_client(FakeDocumentEngineFactory(), engine="docling") as client:
        schema = await served_schema(client)
    jsonschema.Draft202012Validator.check_schema(schema)
    parsed = validate(scanscribe.export_document(every_kind(), "json"), schema)
    assert {block["kind"] for block in parsed["pages"][0]["blocks"]} == set(
        typing.get_args(BlockKind)
    )


async def test_the_schema_lists_exactly_scanscribes_block_kinds() -> None:
    async with stdio_client(FakeDocumentEngineFactory(), engine="docling") as client:
        schema = await served_schema(client)
    assert schema["$defs"]["block"]["properties"]["kind"]["enum"] == list(
        typing.get_args(BlockKind)
    )
