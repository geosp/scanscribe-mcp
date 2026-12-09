"""JSON results and their schema on a Docling server (JSON plan, phase 01).

R1-R14, with fake engines only: nothing here imports PyTorch, Transformers or docling-core.
"""

from __future__ import annotations

import json
import typing
from pathlib import Path
from typing import Any

import jsonschema
import pytest
import scanscribe
from fastmcp import Client
from mcp_types import TextResourceContents
from scanscribe import BBox, Block, BlockKind, DocumentResult, PageResult

from scanscribe_mcp.ocr_service import (
    SCHEMA_FILE,
    SCHEMA_URI,
    OcrService,
    json_document,
    json_fit,
    json_pages,
)

from .fakes import FakeDocumentEngineFactory, make_pages
from .http_helpers import http_server
from .service_helpers import docling, exported, running_service, stdio_client, wait_for

SCHEMA = json.loads(SCHEMA_FILE.read_text())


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
    assert schema["$id"] == SCHEMA_URI  # I8: the schema names itself as the server serves it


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


# --- JSON jobs (tasks 2.1-2.4; D1-D3, R1-R8) -----------------------------------------------


def json_job(service: OcrService, folder: Path) -> str:
    job = service.start_job(input_path=str(folder), format="json")
    done = wait_for(service, job.id)
    assert done.state.value == "succeeded", done.error
    return job.id


def page_numbers(document: dict[str, Any]) -> list[int]:
    return [page["number"] for page in document["pages"]]


def test_a_docling_server_takes_json(tmp_path: Path) -> None:
    folder = make_pages(tmp_path / "pages", 1)
    with docling() as service:
        job = service.start_job(input_path=str(folder), format="json")
        assert job.options.format == "json"


def test_a_paddle_server_refuses_json(tmp_path: Path) -> None:
    folder = make_pages(tmp_path / "pages", 1)
    with (
        running_service() as service,
        pytest.raises(ValueError, match="'json' needs the Docling engine.*Paddle"),
    ):
        service.start_job(input_path=str(folder), format="json")


def test_the_whole_result_equals_scanscribes_export(tmp_path: Path) -> None:
    folder = make_pages(tmp_path / "pages", 6)
    factory = FakeDocumentEngineFactory(truncated=frozenset({2}), unreadable=frozenset({3}))
    with docling(factory) as service:
        job_id = json_job(service, folder)
        whole = service.whole_text(job_id)
        reply = service.result(job_id)
    assert whole == exported(factory, "json")
    assert reply.text == whole and reply.next_first_page is None
    assert page_numbers(validate(whole, SCHEMA)) == [1, 2, 3, 4, 5, 6]


def test_the_serializer_equals_scanscribe_on_every_kind() -> None:
    """R3 with boxes, rows and empty fields, which the fake engine doesn't make."""
    result = every_kind()
    header, pages = json_pages(result)
    assert json_document(header, pages) == scanscribe.export_document(result, "json")
    for k in range(len(pages) + 1):
        one = DocumentResult(result.engine, result.model_revision, result.pages[:k])
        assert json_document(header, pages[:k]) == scanscribe.export_document(one, "json")


def test_the_fit_matches_the_written_length() -> None:
    """json_fit measures without writing; k pages fit exactly in the length they're written in."""
    header, pages = json_pages(every_kind())
    for k in range(1, len(pages) + 1):
        length = len(json_document(header, pages[:k]))
        assert json_fit(header, pages, length) == k
        assert json_fit(header, pages, length - 1) == k - 1


def test_a_range_is_one_document_of_those_pages(tmp_path: Path) -> None:
    folder = make_pages(tmp_path / "pages", 5)
    with docling() as service:
        job_id = json_job(service, folder)
        reply = service.result(job_id, 2, 3)
    assert reply.text is not None
    assert page_numbers(validate(reply.text, SCHEMA)) == [2, 3]
    assert (reply.first_page, reply.last_page, reply.next_first_page) == (2, 3, None)
    assert reply.chars == len(reply.text)


def test_a_long_whole_result_is_cut_after_the_last_page_that_fits(tmp_path: Path) -> None:
    folder = make_pages(tmp_path / "pages", 5)
    with docling() as service:
        job_id = json_job(service, folder)
        whole = service.whole_text(job_id)
        two_pages = service.result(job_id, 1, 2).text
        assert two_pages is not None
        service.config = service.config.model_copy(update={"max_inline_chars": len(two_pages)})
        reply = service.result(job_id)
    assert reply.text == two_pages
    assert page_numbers(validate(reply.text, SCHEMA)) == [1, 2]
    assert (reply.first_page, reply.last_page, reply.next_first_page) == (1, 2, 3)
    assert reply.chars == len(whole)


def test_a_range_is_cut_the_same_way(tmp_path: Path) -> None:
    folder = make_pages(tmp_path / "pages", 5)
    with docling() as service:
        job_id = json_job(service, folder)
        three = service.result(job_id, 2, 4).text
        assert three is not None
        service.config = service.config.model_copy(update={"max_inline_chars": len(three) - 1})
        reply = service.result(job_id, 2, 5)
    assert reply.text is not None
    assert page_numbers(validate(reply.text, SCHEMA)) == [2, 3]
    assert (reply.first_page, reply.last_page, reply.next_first_page) == (2, 3, 4)


def test_a_first_page_over_the_limit_returns_nothing_inline(tmp_path: Path) -> None:
    folder = make_pages(tmp_path / "pages", 3)
    with docling(max_inline_chars=100) as service:
        job_id = json_job(service, folder)
        whole = service.result(job_id)
        ranged = service.result(job_id, 2, 3)
    assert whole.text is None and whole.next_first_page is None and whole.first_page is None
    assert ranged.text is None and ranged.next_first_page == 2  # as text does


def test_output_path_writes_the_whole_document(tmp_path: Path) -> None:
    folder = make_pages(tmp_path / "pages", 3)
    with docling() as service:
        job_id = json_job(service, folder)
        path, chars = service.write_result(job_id, str(tmp_path / "out.json"))
        whole = service.whole_text(job_id)
    assert path.read_text() == whole and chars == len(whole)


async def test_a_json_result_is_stored_and_served_as_json(tmp_path: Path) -> None:
    folder = make_pages(tmp_path / "pages", 2)
    async with http_server(
        tmp_path, document_factory=FakeDocumentEngineFactory(), engine="docling"
    ) as s:
        ocr = s.service.ocr
        assert ocr is not None
        ocr.local_paths = True  # a server-side input, so the test needs no upload
        job_id = json_job(ocr, folder)
        document = ocr.result_document(job_id)
        assert document is not None and document.filename == f"ocr-{job_id}.json"
        meta = ocr.store.metadata(document)  # type: ignore[union-attr]
        assert meta["format"] == "json" and meta["pages"] == 2
        response = await s.http.get(document.url)
        whole = ocr.whole_text(job_id)
    assert response.headers["content-type"] == "application/json"
    assert response.headers["content-disposition"].startswith("attachment")
    assert response.text == whole


# --- get_ocr_result's replies (task 2.5; D3, D6, R6, R9, R11) ------------------------------


async def test_every_json_reply_names_the_schema_and_has_the_url(tmp_path: Path) -> None:
    folder = make_pages(tmp_path / "pages", 4)
    async with http_server(
        tmp_path, document_factory=FakeDocumentEngineFactory(), engine="docling"
    ) as s:
        ocr = s.service.ocr
        assert ocr is not None
        ocr.local_paths = True  # a server-side input, so the test needs no upload
        job_id = json_job(ocr, folder)
        url = f"/ocr-{job_id}.json"
        call = s.mcp.call_tool

        whole = (await call("get_ocr_result", {"job_id": job_id})).structured_content
        ranged = (
            await call("get_ocr_result", {"job_id": job_id, "first_page": 2, "last_page": 3})
        ).structured_content
        two_pages = ranged["text"] if ranged else ""
        ocr.config = ocr.config.model_copy(update={"max_inline_chars": len(two_pages) + 1})
        cut = (await call("get_ocr_result", {"job_id": job_id})).structured_content
        cut_range = (
            await call("get_ocr_result", {"job_id": job_id, "first_page": 2, "last_page": 4})
        ).structured_content
        ocr.config = ocr.config.model_copy(update={"max_inline_chars": 100})
        too_long = (await call("get_ocr_result", {"job_id": job_id})).structured_content
        range_too_long = (
            await call("get_ocr_result", {"job_id": job_id, "first_page": 2, "last_page": 3})
        ).structured_content

    for reply in (whole, ranged, cut, cut_range, too_long, range_too_long):
        assert reply is not None
        assert reply["schema"] == SCHEMA_URI and SCHEMA_URI in reply["message"]
        assert reply["url"].endswith(url)
    assert whole is not None and ranged is not None and cut is not None and too_long is not None
    assert page_numbers(validate(whole["text"], SCHEMA)) == [1, 2, 3, 4]
    assert page_numbers(validate(ranged["text"], SCHEMA)) == [2, 3]

    assert page_numbers(validate(cut["text"], SCHEMA)) == [1, 2]
    assert (cut["first_page"], cut["last_page"], cut["next_first_page"]) == (1, 2, 3)
    assert cut["chars"] == whole["chars"] and cut["inline"] is True
    assert "pages 1 to 2 of 4" in cut["message"]
    assert "continue with first_page=3" in cut["message"]

    assert too_long["text"] is None and too_long["next_first_page"] is None
    assert "no text is returned" in too_long["message"]
    assert "page ranges" in too_long["message"] and "download it" in too_long["message"]

    # I2: the two range replies no other test reaches.
    assert cut_range is not None and range_too_long is not None
    assert page_numbers(validate(cut_range["text"], SCHEMA)) == [2, 3]
    assert "continue with first_page=4" in cut_range["message"]
    assert range_too_long["text"] is None and range_too_long["next_first_page"] == 2
    assert "Page 2 alone is longer" in range_too_long["message"]


async def test_text_and_markdown_replies_have_no_schema(tmp_path: Path) -> None:
    folder = make_pages(tmp_path / "pages", 1)
    async with stdio_client(FakeDocumentEngineFactory(), engine="docling") as client:
        for format in ("text", "markdown"):
            started = await client.call_tool(
                "start_ocr_job", {"input_path": str(folder), "format": format}
            )
            assert started.structured_content is not None
            job_id = started.structured_content["job_id"]
            await client.call_tool("get_ocr_job", {"job_id": job_id, "wait_s": 10})
            reply = await client.call_tool("get_ocr_result", {"job_id": job_id})
            assert reply.structured_content is not None
            assert "schema" not in reply.structured_content
            assert "scanscribe://" not in reply.structured_content["message"]


# --- agent-facing text (task 3.1; R14) -----------------------------------------------------


@pytest.mark.parametrize("engine", ["paddle", "docling"])
async def test_descriptions_name_json_and_its_schema_on_docling(engine: str) -> None:
    async with stdio_client(FakeDocumentEngineFactory(), engine=engine) as client:
        detailed = (await client.call_tool("get_instructions", {})).structured_content
        search = await client.call_tool("search_tools", {"query": "ocr job result"})
    assert detailed is not None and search.structured_content is not None
    tools = {hit["name"]: str(hit) for hit in search.structured_content["result"]}
    texts = [detailed["result"], tools["start_ocr_job"], tools["get_ocr_result"]]
    for text in texts:
        if engine == "docling":
            assert "json" in text.lower() and SCHEMA_URI in text
        else:  # `format`'s shared description names json "on a Docling server"; nothing more
            assert SCHEMA_URI not in text
    if engine == "paddle":
        assert "json" not in detailed["result"].lower()


# --- implementation review round 1 (I1-I3, I8) ---------------------------------------------


async def test_output_path_through_the_tool_writes_and_names_the_schema(tmp_path: Path) -> None:
    """I1, I3: R8 and R11 on the output_path reply, through a real client."""
    folder = make_pages(tmp_path / "pages", 3)
    out = tmp_path / "out.json"
    async with stdio_client(FakeDocumentEngineFactory(), engine="docling") as client:
        started = await client.call_tool(
            "start_ocr_job", {"input_path": str(folder), "format": "json"}
        )
        assert started.structured_content is not None
        job_id = started.structured_content["job_id"]
        await client.call_tool("get_ocr_job", {"job_id": job_id, "wait_s": 10})
        whole = await client.call_tool("get_ocr_result", {"job_id": job_id})
        wrote = await client.call_tool(
            "get_ocr_result", {"job_id": job_id, "output_path": str(out)}
        )
    assert whole.structured_content is not None and wrote.structured_content is not None
    assert out.read_text() == whole.structured_content["text"]
    assert page_numbers(validate(out.read_text(), SCHEMA)) == [1, 2, 3]
    assert wrote.structured_content["schema"] == SCHEMA_URI
    assert SCHEMA_URI in wrote.structured_content["message"]


def test_a_json_range_out_of_range_is_refused_as_for_text(tmp_path: Path) -> None:
    """I6: JSON ranges share the text path's check."""
    folder = make_pages(tmp_path / "pages", 3)
    with docling() as service:
        job_id = json_job(service, folder)
        with pytest.raises(ValueError, match="pages 2 to 5 are out of range; the result has 3"):
            service.result(job_id, 2, 5)
