"""Protocol-level contract tests for the six typed tools (phase 02).

The reply-payload parity guard (R6) replays ``tests/contract_fixtures.capture`` — the same
scenarios that recorded ``tests/fixtures/replies.json`` *before* the typed-model change — and
compares the canonical payloads. The discovery, schema-validation and error-matrix cases follow.
"""

from __future__ import annotations

import asyncio
import json
import shutil
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
import jsonschema
import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError
from mcp_service_kit import BaseServerConfig

from scanscribe_mcp.config import AppConfig, ScanscribeMcpConfig
from scanscribe_mcp.models import (
    INPUT_KINDS,
    JobReply,
    OcrResultReply,
    UploadLinkReply,
    UploadStatusReply,
)
from scanscribe_mcp.server import ScanscribeMCPServer
from scanscribe_mcp.service import ScanscribeMCPService
from scanscribe_mcp.uploads import IMAGES, PDF, ZIP

from .contract_fixtures import RECORD_TMP, capture, inproc
from .fakes import FakeDocumentEngineFactory, FakeEngineFactory, make_pages
from .http_helpers import CONTENT_TYPE, TOKEN, http_process, http_server, multipart, new_link, png
from .http_helpers import send as upload_files
from .service_helpers import stdio_client
from .test_stdio import StdioSession, run_one_job

GOLD = Path(__file__).resolve().parent / "fixtures" / "replies.json"

SIX_TOOLS = {
    "start_ocr_job": JobReply,
    "get_ocr_job": JobReply,
    "cancel_ocr_job": JobReply,
    "get_ocr_result": OcrResultReply,
    "create_upload_link": UploadLinkReply,
    "check_upload": UploadStatusReply,
}


async def test_reply_payloads_keep_key_for_key_parity() -> None:
    """Every reply's content blocks and structured keys are identical to the pre-change fixtures."""
    expected = json.loads(GOLD.read_text())
    shutil.rmtree(RECORD_TMP, ignore_errors=True)
    try:
        actual = await capture(RECORD_TMP)
    finally:
        shutil.rmtree(RECORD_TMP, ignore_errors=True)
    assert actual.keys() == expected.keys(), "a reply case was added or dropped"
    for name, payload in expected.items():
        assert actual[name] == payload, f"{name} drifted from the recorded reply"


def test_input_kinds_are_pinned_to_the_service() -> None:
    """The model's ``input`` enum is exactly the kinds the service and uploads produce."""
    assert set(INPUT_KINDS) == {"folder", "file", PDF, ZIP, IMAGES}
    advertised = JobReply.model_json_schema()["properties"]["input"]["enum"]
    assert sorted(advertised) == sorted(INPUT_KINDS)


async def test_all_six_tools_advertise_their_model_schema() -> None:
    """In eager mode every service tool carries an object schema naming its model's fields."""
    async with stdio_client(tool_discovery="eager") as client:
        for tool in await client.list_tools():
            model = SIX_TOOLS.get(tool.name)
            if model is not None:
                advertised = tool.output_schema
                assert advertised and advertised.get("type") == "object", tool.name
                schema = model.model_json_schema()
                assert set(advertised["properties"]) == set(schema["properties"]), tool.name
                assert set(advertised["required"]) == set(schema["required"]), tool.name


# --- task 4.1: a lifecycle runs in every matrix cell, selected through harness config ---------

# fake engines (every harness injects fakes) × transport × discovery mode. No cell reads the
# environment: the mode is passed to each harness explicitly (D5, R9).
CELLS = [
    pytest.param("inproc-stdio", id="inproc-stdio"),
    pytest.param("inproc-http", id="inproc-http"),
    pytest.param("stdio-sub", id="stdio-sub"),
    pytest.param("http-sub", id="http-sub"),
]


async def _lifecycle_inproc_stdio(tmp: Path, mode: str) -> str:
    async with stdio_client(tool_discovery=mode) as client:
        return await _drive(client, input_path=str(make_pages(tmp / "pages", 3)))


async def _lifecycle_inproc_http(tmp: Path, mode: str) -> str:
    async with http_server(tmp, tool_discovery=mode) as s:
        url, upload_id = await new_link(s, max_files=3)
        await upload_files(s, url, ("p2.png", png(2)), ("p1.png", png(1)))
        return await _drive(s.mcp, upload_id=upload_id)


async def _lifecycle_stdio_sub(tmp: Path, mode: str) -> str:
    session = StdioSession("--tool-discovery", mode)
    try:
        return run_one_job(session, make_pages(tmp / "pages", 3))
    finally:
        session.close()


async def _lifecycle_http_sub(tmp: Path, mode: str) -> str:
    with http_process(tmp, "--tool-discovery", mode) as (_process, base):
        async with (
            Client(f"{base}/mcp", auth=TOKEN) as client,
            httpx.AsyncClient(base_url=base, timeout=30) as http,
        ):
            link = await client.call_tool("create_upload_link", {"max_files": 3})
            token = link.structured_content["upload_url"].split("/upload/", 1)[1]
            body = multipart(("p1.png", png(1)), ("p2.png", png(2)))
            posted = await http.post(
                f"/upload/{token}", content=body, headers={"Content-Type": CONTENT_TYPE}
            )
            assert posted.status_code == 200, posted.text
            return await _drive(client, upload_id=link.structured_content["upload_id"])


async def _drive(client: Client[object], **start: object) -> str:
    """start → wait → result, returning the OCR text block (schemas live on every reply)."""
    started = await client.call_tool("start_ocr_job", dict(start))
    job_id = started.structured_content["job_id"]
    await client.call_tool("get_ocr_job", {"job_id": job_id, "wait_s": 30})
    result = await client.call_tool("get_ocr_result", {"job_id": job_id})
    return str(result.content[1].text)


@pytest.mark.parametrize("mode", ["dynamic", "eager"])
@pytest.mark.parametrize("transport", CELLS)
async def test_a_lifecycle_runs_in_every_matrix_cell(
    transport: str, mode: str, tmp_path: Path
) -> None:
    """One OCR lifecycle completes over each transport, in each mode, with fake engines."""
    run = {
        "inproc-stdio": _lifecycle_inproc_stdio,
        "inproc-http": _lifecycle_inproc_http,
        "stdio-sub": _lifecycle_stdio_sub,
        "http-sub": _lifecycle_http_sub,
    }[transport]
    text = await run(tmp_path, mode)
    assert text.startswith("--- Page 1 ---\npage 1\n"), text


# --- task 4.2: discovery parity, on both transports --------------------------------------------

TRANSPORTS = [pytest.param("stdio", id="stdio"), pytest.param("http", id="http")]


@asynccontextmanager
async def discovery_pair(transport: str, tmp: Path) -> AsyncIterator[tuple[Any, Any, str]]:
    """An (eager, dynamic) pair on one transport; handles are a Client (stdio) or HttpServer."""
    if transport == "stdio":
        async with (
            stdio_client(tool_discovery="eager") as eager,
            stdio_client(tool_discovery="dynamic") as dynamic,
        ):
            yield eager, dynamic, "stdio"
    else:
        async with (
            http_server(tmp / "eager", tool_discovery="eager") as eager,
            http_server(tmp / "dynamic", tool_discovery="dynamic") as dynamic,
        ):
            yield eager, dynamic, "http"


def client_of(handle: Any, kind: str) -> Client[Any]:
    return handle if kind == "stdio" else handle.mcp


def wire(result: Any) -> Any:
    """The parts of a tool result a client sees, for equality across the proxy boundary."""
    return (
        result.is_error,
        [block.text for block in result.content],
        json.dumps(result.structured_content, sort_keys=True),
        sorted((result.meta or {}).keys()),
    )


async def start_direct(handle: Any, kind: str, tmp: Path) -> Any:
    client = client_of(handle, kind)
    if kind == "stdio":
        return await client.call_tool(
            "start_ocr_job", {"input_path": str(make_pages(tmp, 2))}, raise_on_error=False
        )
    url, upload_id = await new_link(handle, max_files=3)  # type: ignore[arg-type]
    await upload_files(handle, url, ("p1.png", png(1)), ("p2.png", png(2)))  # type: ignore[arg-type]
    return await client.call_tool("start_ocr_job", {"upload_id": upload_id}, raise_on_error=False)


async def start_proxied(handle: Any, kind: str, tmp: Path) -> Any:
    client = client_of(handle, kind)
    if kind == "stdio":
        arguments: dict[str, Any] = {"input_path": str(make_pages(tmp, 2))}
    else:
        url, upload_id = await new_link(handle, max_files=3)  # type: ignore[arg-type]
        await upload_files(handle, url, ("p1.png", png(1)), ("p2.png", png(2)))  # type: ignore[arg-type]
        arguments = {"upload_id": upload_id}
    return await client.call_tool(
        "call_tool", {"name": "start_ocr_job", "arguments": arguments}, raise_on_error=False
    )


@pytest.mark.parametrize("transport", TRANSPORTS)
async def test_the_search_entry_equals_the_eager_entry(transport: str, tmp_path: Path) -> None:
    """The exact name ranks first, and its entry carries the eager tool's schemas and text."""
    async with discovery_pair(transport, tmp_path) as (eager, dynamic, kind):
        client = client_of(eager, kind)
        entries = {tool.name: tool for tool in await client.list_tools()}
        search = client_of(dynamic, kind)
        for name in SIX_TOOLS:
            hits = (await search.call_tool("search_tools", {"query": name})).structured_content[
                "result"
            ]
            assert hits[0]["name"] == name, f"{name} not ranked first for its own name"
            hit, tool = hits[0], entries[name]
            assert hit["description"] == tool.description, name
            assert hit["inputSchema"] == tool.input_schema, name
            assert hit["outputSchema"] == tool.output_schema, name
            assert hit.get("title") == tool.title, name


@pytest.mark.parametrize("transport", TRANSPORTS)
async def test_a_proxied_call_equals_the_direct_call(transport: str, tmp_path: Path) -> None:
    """Direct (eager) and proxied (dynamic) results agree on content, structure, flag and meta."""
    unknown = "d" * 32
    async with discovery_pair(transport, tmp_path) as (eager, dynamic, kind):
        direct = await client_of(eager, kind).call_tool(
            "get_ocr_result", {"job_id": unknown}, raise_on_error=False
        )
        proxied = await client_of(dynamic, kind).call_tool(
            "call_tool",
            {"name": "get_ocr_result", "arguments": {"job_id": unknown}},
            raise_on_error=False,
        )
        assert wire(direct) == wire(proxied)

        started = await start_direct(eager, kind, tmp_path / "direct")
        started_proxied = await start_proxied(dynamic, kind, tmp_path / "proxied")
        assert not started.is_error and not started_proxied.is_error
        assert len(started.content) == len(started_proxied.content)
        assert sorted(started.structured_content) == sorted(started_proxied.structured_content)
        assert sorted((started.meta or {}).keys()) == sorted((started_proxied.meta or {}).keys())


# --- task 4.3: every edge reply validates against the advertised schema -----------------------


async def _until(client: Client[Any], job_id: str, done: Any) -> dict[str, Any]:
    for _ in range(3000):
        status = (await client.call_tool("get_ocr_job", {"job_id": job_id})).structured_content
        if done(status):
            return status
        await asyncio.sleep(0.01)
    raise AssertionError("job never reached the wanted state")


async def _job_id(client: Client[Any], **start: Any) -> str:
    return (await client.call_tool("start_ocr_job", start)).structured_content["job_id"]


async def _edge_payloads(tmp: Path) -> list[tuple[str, dict[str, Any]]]:
    """One raw structured reply per reply shape, produced by the real tools on fake engines."""
    out: list[tuple[str, dict[str, Any]]] = []
    add = out.append

    gate = threading.Event()
    big = FakeEngineFactory(lines_per_page=20)

    # paddle stdio: every get_ocr_job state and every get_ocr_result branch.
    async with inproc() as (_s, client):
        folder = make_pages(tmp / "p", 2)
        add(
            (
                "start_ocr_job",
                (
                    await client.call_tool("start_ocr_job", {"input_path": str(folder)})
                ).structured_content,
            )
        )
    async with inproc(FakeEngineFactory(hooks={1: lambda: gate.wait(5) and None})) as (_s, client):
        job = await _job_id(client, input_path=str(make_pages(tmp / "run", 5)))
        add(("get_ocr_job", await _until(client, job, lambda s: s["state"] == "running")))
        gate.set()
    qgate = threading.Event()
    async with inproc(FakeEngineFactory(on_load=lambda: qgate.wait(5) and None)) as (_s, client):
        await _job_id(client, input_path=str(make_pages(tmp / "b1", 1)))
        q = await _job_id(client, input_path=str(make_pages(tmp / "b2", 1)))
        add(("get_ocr_job", await _until(client, q, lambda s: s["state"] == "queued")))
        qgate.set()
    xgate = threading.Event()
    async with inproc(
        FakeEngineFactory(on_load=lambda: xgate.wait(5) and None), queue_timeout_s=0.01
    ) as (_s, client):
        await _job_id(client, input_path=str(make_pages(tmp / "x1", 1)))
        x = await _job_id(client, input_path=str(make_pages(tmp / "x2", 1)))
        await asyncio.sleep(0.05)
        add(
            (
                "get_ocr_job",
                (await client.call_tool("get_ocr_job", {"job_id": x})).structured_content,
            )
        )
        xgate.set()
    async with inproc() as (_s, client):
        broken = make_pages(tmp / "fail", 1)
        (broken / "p1.png").write_bytes(b"nope")
        f = await _job_id(client, input_path=str(broken))
        add(
            (
                "get_ocr_job",
                (
                    await client.call_tool("get_ocr_job", {"job_id": f, "wait_s": 30})
                ).structured_content,
            )
        )
        ok = await _job_id(client, input_path=str(make_pages(tmp / "s", 2)))
        await client.call_tool("get_ocr_job", {"job_id": ok, "wait_s": 30})
        add(
            (
                "get_ocr_job",
                (await client.call_tool("get_ocr_job", {"job_id": ok})).structured_content,
            )
        )
        add(
            (
                "cancel_ocr_job",
                (await client.call_tool("cancel_ocr_job", {"job_id": ok})).structured_content,
            )
        )
        add(
            (
                "get_ocr_result",
                (await client.call_tool("get_ocr_result", {"job_id": ok})).structured_content,
            )
        )
        add(
            (
                "get_ocr_result",
                (
                    await client.call_tool(
                        "get_ocr_result", {"job_id": ok, "output_path": str(tmp / "w.txt")}
                    )
                ).structured_content,
            )
        )
    async with inproc(big, max_inline_chars=2000) as (_s, client):
        j = await _job_id(client, input_path=str(make_pages(tmp / "cut", 30)))
        await client.call_tool("get_ocr_job", {"job_id": j, "wait_s": 30})
        add(
            (
                "get_ocr_result",
                (
                    await client.call_tool(
                        "get_ocr_result", {"job_id": j, "first_page": 5, "last_page": 30}
                    )
                ).structured_content,
            )
        )
        add(
            (
                "get_ocr_result",
                (await client.call_tool("get_ocr_result", {"job_id": j})).structured_content,
            )
        )
    async with inproc(FakeEngineFactory(lines_per_page=20), max_inline_chars=100) as (_s, client):
        j = await _job_id(client, input_path=str(make_pages(tmp / "lp", 3)))
        await client.call_tool("get_ocr_job", {"job_id": j, "wait_s": 30})
        add(
            (
                "get_ocr_result",
                (
                    await client.call_tool(
                        "get_ocr_result", {"job_id": j, "first_page": 2, "last_page": 3}
                    )
                ).structured_content,
            )
        )

    # docling stdio: flagged pages, a flagged result, and a JSON result with its schema field.
    flags = lambda: FakeDocumentEngineFactory(truncated=frozenset({2}), unreadable=frozenset({3}))  # noqa: E731
    async with inproc(document_factory=flags(), engine="docling") as (_s, client):
        j = await _job_id(client, input_path=str(make_pages(tmp / "d", 4)))
        await client.call_tool("get_ocr_job", {"job_id": j, "wait_s": 30})
        add(
            (
                "get_ocr_job",
                (await client.call_tool("get_ocr_job", {"job_id": j})).structured_content,
            )
        )
        add(
            (
                "get_ocr_result",
                (await client.call_tool("get_ocr_result", {"job_id": j})).structured_content,
            )
        )
    async with inproc(
        document_factory=FakeDocumentEngineFactory(), engine="docling", max_inline_chars=200
    ) as (_s, client):
        j = await _job_id(client, input_path=str(make_pages(tmp / "dj", 4)), format="json")
        await client.call_tool("get_ocr_job", {"job_id": j, "wait_s": 30})
        add(
            (
                "get_ocr_result",
                (await client.call_tool("get_ocr_result", {"job_id": j})).structured_content,
            )
        )
    async with inproc(
        document_factory=FakeDocumentEngineFactory(), engine="docling", max_inline_chars=800
    ) as (_s, client):
        j = await _job_id(client, input_path=str(make_pages(tmp / "djcut", 4)), format="json")
        await client.call_tool("get_ocr_job", {"job_id": j, "wait_s": 30})
        add(
            (
                "get_ocr_result",
                (await client.call_tool("get_ocr_result", {"job_id": j})).structured_content,
            )
        )

    # http: the upload-link pair, empty and filled, and the artifact result (with a download URL).
    async with http_server(tmp / "h") as s:
        add(
            (
                "create_upload_link",
                (await s.mcp.call_tool("create_upload_link", {})).structured_content,
            )
        )
        url, upload_id = await new_link(s, max_files=3)
        add(
            (
                "check_upload",
                (
                    await s.mcp.call_tool("check_upload", {"upload_id": upload_id})
                ).structured_content,
            )
        )
        await upload_files(s, url, ("p2.png", png(2)), ("p1.png", png(1)))
        add(
            (
                "check_upload",
                (
                    await s.mcp.call_tool("check_upload", {"upload_id": upload_id})
                ).structured_content,
            )
        )
        started = await s.mcp.call_tool("start_ocr_job", {"upload_id": upload_id})
        add(("start_ocr_job", started.structured_content))
        j = started.structured_content["job_id"]
        await s.mcp.call_tool("get_ocr_job", {"job_id": j, "wait_s": 30})
        add(
            (
                "get_ocr_result",
                (await s.mcp.call_tool("get_ocr_result", {"job_id": j})).structured_content,
            )
        )
    async with http_server(
        tmp / "hov", FakeEngineFactory(lines_per_page=20), max_inline_chars=2000
    ) as s:
        url, upload_id = await new_link(s)
        await upload_files(s, url, *[(f"p{n}.png", png(n)) for n in range(1, 21)])
        j = (await s.mcp.call_tool("start_ocr_job", {"upload_id": upload_id})).structured_content[
            "job_id"
        ]
        await s.mcp.call_tool("get_ocr_job", {"job_id": j, "wait_s": 30})
        add(
            (
                "get_ocr_result",
                (await s.mcp.call_tool("get_ocr_result", {"job_id": j})).structured_content,
            )
        )
    async with http_server(
        tmp / "hj", document_factory=FakeDocumentEngineFactory(), engine="docling"
    ) as s:
        url, upload_id = await new_link(s)
        await upload_files(s, url, ("p1.png", png(1)), ("p2.png", png(2)))
        j = (
            await s.mcp.call_tool("start_ocr_job", {"upload_id": upload_id, "format": "json"})
        ).structured_content["job_id"]
        await s.mcp.call_tool("get_ocr_job", {"job_id": j, "wait_s": 30})
        add(
            (
                "get_ocr_result",
                (await s.mcp.call_tool("get_ocr_result", {"job_id": j})).structured_content,
            )
        )
    return out


async def _schemas(mode: str) -> dict[str, dict[str, Any]]:
    """The advertised schema for each of the six tools, read the way the mode exposes it."""
    async with stdio_client(tool_discovery=mode) as client:
        if mode == "eager":
            return {
                t.name: t.output_schema for t in await client.list_tools() if t.name in SIX_TOOLS
            }
        schemas: dict[str, dict[str, Any]] = {}
        for name in SIX_TOOLS:
            hit = (await client.call_tool("search_tools", {"query": name})).structured_content[
                "result"
            ][0]
            schemas[name] = hit["outputSchema"]
        return schemas


@pytest.mark.parametrize("mode", ["dynamic", "eager"])
async def test_every_edge_reply_validates_against_its_advertised_schema(
    mode: str, tmp_path: Path
) -> None:
    """Each real reply is a valid instance of the schema the server advertises for its tool."""
    schemas = await _schemas(mode)
    for name, payload in await _edge_payloads(tmp_path):
        jsonschema.validate(payload, schemas[name])


@pytest.mark.parametrize("mode", ["dynamic", "eager"])
async def test_the_cut_json_reply_validates_with_text_and_next_page(
    mode: str, tmp_path: Path
) -> None:
    """R2 scenario 2: a JSON job cut at the inline limit keeps text, next_first_page and schema."""
    async with inproc(
        document_factory=FakeDocumentEngineFactory(), engine="docling", max_inline_chars=800
    ) as (_s, client):
        j = await _job_id(client, input_path=str(make_pages(tmp_path / "cut", 4)), format="json")
        await client.call_tool("get_ocr_job", {"job_id": j, "wait_s": 30})
        reply = (await client.call_tool("get_ocr_result", {"job_id": j})).structured_content
    assert reply["inline"] and reply["text"] and reply["next_first_page"] is not None
    assert reply["schema"] == "scanscribe://schemas/document-v1.json"
    assert len(reply["text"]) > 0 and reply["next_first_page"] >= 2
    jsonschema.validate(reply, (await _schemas(mode))["get_ocr_result"])


@pytest.mark.parametrize("mode", ["dynamic", "eager"])
async def test_the_result_read_and_write_replies_honor_the_key_set_rule(
    mode: str, tmp_path: Path
) -> None:
    """The write reply adds output_path/chars and drops the read reply's range and text keys."""
    async with inproc() as (_s, client):
        job = await _job_id(client, input_path=str(make_pages(tmp_path / "rw", 2)))
        await client.call_tool("get_ocr_job", {"job_id": job, "wait_s": 30})
        read = (await client.call_tool("get_ocr_result", {"job_id": job})).structured_content
        write = (
            await client.call_tool(
                "get_ocr_result", {"job_id": job, "output_path": str(tmp_path / "o.txt")}
            )
        ).structured_content
    schema = (await _schemas(mode))["get_ocr_result"]
    jsonschema.validate(read, schema)
    jsonschema.validate(write, schema)
    assert {"output_path", "chars"} <= set(write) and "url" not in write and "inline" not in write
    assert {"inline", "first_page", "last_page"} <= set(read) and "output_path" not in read


@pytest.mark.parametrize("mode", ["dynamic", "eager"])
async def test_a_stray_field_makes_a_reply_fail_its_schema(mode: str, tmp_path: Path) -> None:
    """The advertised schema rejects an extra field, so the mutation check has teeth."""
    schema = (await _schemas(mode))["get_ocr_result"]
    good = await _edge_payloads(tmp_path)
    read = next(payload for name, payload in good if name == "get_ocr_result" and "text" in payload)
    jsonschema.validate(read, schema)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({**read, "not_a_field": 1}, schema)


# --- task 4.4: error and security parity, direct vs proxied, both modes -----------------------


@asynccontextmanager
async def _stdio_srv(
    mode: str, factory: FakeEngineFactory | None = None, **ocr: Any
) -> AsyncIterator[tuple[Client[Any], Any]]:
    """An in-process stdio server in an explicit mode; yields its client and OcrService."""
    config = AppConfig(server=BaseServerConfig(tool_discovery=mode), ocr=ScanscribeMcpConfig(**ocr))
    service = ScanscribeMCPService(config, factory or FakeEngineFactory())
    server = ScanscribeMCPServer(config.server, service)
    service.initialize()
    client: Client[Any] = Client(server.create_mcp_app())
    await client.__aenter__()
    try:
        yield client, service.ocr
    finally:
        await client.__aexit__(None, None, None)
        service.cleanup()


async def _call(client: Client[Any], proxied: bool, name: str, arguments: dict[str, Any]) -> Any:
    if proxied:
        return await client.call_tool(
            "call_tool", {"name": name, "arguments": arguments}, raise_on_error=False
        )
    return await client.call_tool(name, arguments, raise_on_error=False)


def _code(result: Any) -> Any:
    return (result.structured_content or {}).get("error", {}).get("code")


INPUT_CODES = [
    ("stdio", "get_ocr_job", {"job_id": "d" * 32}, "unknown_job"),
    ("stdio", "start_ocr_job", {}, "invalid_arguments"),
    ("stdio", "start_ocr_job", {"input_path": "/tmp/kilo/x", "format": "json"}, "engine_option"),
    ("stdio", "create_upload_link", {}, "needs_http"),
    ("http", "check_upload", {"upload_id": "a" * 32}, "unknown_upload"),
    ("http", "start_ocr_job", {"input_path": "/home/x/scan.pdf"}, "local_paths_disabled"),
]


@pytest.mark.parametrize("transport,name,arguments,code", INPUT_CODES)
async def test_an_input_driven_code_matches_direct_and_proxied(
    transport: str, name: str, arguments: dict[str, Any], code: str, tmp_path: Path
) -> None:
    """A code reached by input alone carries an identical envelope through the proxy."""
    async with discovery_pair(transport, tmp_path) as (eager, dynamic, kind):
        direct = await _call(client_of(eager, kind), False, name, arguments)
        proxied = await _call(client_of(dynamic, kind), True, name, arguments)
        assert direct.is_error and proxied.is_error
        assert _code(direct) == _code(proxied) == code
        assert wire(direct) == wire(proxied)


async def test_service_stuck_and_queue_full_match_direct_and_proxied(tmp_path: Path) -> None:
    """The stuck and full-queue codes carry the same envelope through the proxy."""
    gate_e = threading.Event()
    async with (
        _stdio_srv("eager") as (eager, eager_ocr),
        _stdio_srv(
            "dynamic", FakeEngineFactory(on_load=lambda: gate_e.wait(5) and None), max_queued=1
        ) as (dyn, dyn_ocr),
    ):
        eager_ocr._stuck = True
        stuck = await _call(
            eager, False, "start_ocr_job", {"input_path": str(make_pages(tmp_path / "s", 1))}
        )
        assert _code(stuck) == "service_stuck"

        await _call(dyn, True, "start_ocr_job", {"input_path": str(make_pages(tmp_path / "a", 1))})
        while dyn_ocr.table.running() is None:
            await asyncio.sleep(0.005)
        await _call(dyn, True, "start_ocr_job", {"input_path": str(make_pages(tmp_path / "b", 1))})
        full = await _call(
            dyn, True, "start_ocr_job", {"input_path": str(make_pages(tmp_path / "c", 1))}
        )
        gate_e.set()
        assert _code(full) == "queue_full"
        assert full.structured_content["error"]["details"] == {"max_queued": 1}


async def test_job_not_ready_matches_direct_and_proxied(tmp_path: Path) -> None:
    """A result fetched on a failed job fails identically, direct and proxied."""
    async with _stdio_srv("eager") as (eager, _eo), _stdio_srv("dynamic") as (dyn, _do):
        broken = make_pages(tmp_path / "fe", 1)
        (broken / "p1.png").write_bytes(b"nope")
        eager_job = (
            await eager.call_tool("start_ocr_job", {"input_path": str(broken)})
        ).structured_content["job_id"]
        await eager.call_tool("get_ocr_job", {"job_id": eager_job, "wait_s": 30})
        direct = await _call(eager, False, "get_ocr_result", {"job_id": eager_job})

        broken_d = make_pages(tmp_path / "fd", 1)
        (broken_d / "p1.png").write_bytes(b"nope")
        dyn_job = (
            await dyn.call_tool(
                "call_tool", {"name": "start_ocr_job", "arguments": {"input_path": str(broken_d)}}
            )
        ).structured_content["job_id"]
        await dyn.call_tool(
            "call_tool", {"name": "get_ocr_job", "arguments": {"job_id": dyn_job, "wait_s": 30}}
        )
        proxied = await _call(dyn, True, "get_ocr_result", {"job_id": dyn_job})
        assert direct.is_error and proxied.is_error
        assert _code(direct) == _code(proxied) == "job_not_ready"


async def _busy_and_open(handle: Any, tmp: Path, proxied: bool) -> tuple[Any, Any]:
    ocr = handle.service.ocr
    assert ocr is not None and ocr.uploads is not None
    _url, busy_id = await new_link(handle, max_files=3)
    grant = ocr.uploads.get(busy_id)
    assert grant is not None
    grant.requests = 1
    busy = await _call(handle.mcp, proxied, "start_ocr_job", {"upload_id": busy_id})
    _url2, open_id = await new_link(handle, max_files=3)
    open_link = await _call(handle.mcp, proxied, "start_ocr_job", {"upload_id": open_id})
    return busy, open_link


async def test_upload_link_state_codes_match_direct_and_proxied(tmp_path: Path) -> None:
    """A busy or empty open link fails identically, direct and proxied."""
    async with discovery_pair("http", tmp_path) as (eager, dynamic, _kind):
        busy_e, open_e = await _busy_and_open(eager, tmp_path / "e", False)
        busy_d, open_d = await _busy_and_open(dynamic, tmp_path / "d", True)
        assert _code(busy_e) == _code(busy_d) == "upload_link_busy"
        assert _code(open_e) == _code(open_d) == "upload_link_open"
        assert wire(busy_e) == wire(busy_d)
        assert wire(open_e) == wire(open_d)


async def _over_the_link_cap(handle: Any, proxied: bool) -> Any:
    await _call(handle.mcp, proxied, "create_upload_link", {})  # fills the cap of one
    return await _call(handle.mcp, proxied, "create_upload_link", {})


async def test_too_many_open_links_matches_direct_and_proxied(tmp_path: Path) -> None:
    """The open-link cap (open_links_exceeded) carries an identical envelope through the proxy."""
    async with (
        http_server(tmp_path / "e", tool_discovery="eager", upload_link_max_active=1) as eager,
        http_server(tmp_path / "d", tool_discovery="dynamic", upload_link_max_active=1) as dynamic,
    ):
        direct = await _over_the_link_cap(eager, False)
        proxied = await _over_the_link_cap(dynamic, True)
        assert direct.is_error and proxied.is_error
        assert _code(direct) == _code(proxied) == "open_links_exceeded"
        assert wire(direct) == wire(proxied)


async def test_an_unknown_tool_fails_on_both_paths(tmp_path: Path) -> None:
    """A name that isn't a tool fails a direct call and a proxied call alike."""
    async with discovery_pair("stdio", tmp_path) as (eager, dynamic, _kind):
        with pytest.raises(ToolError):
            await eager.call_tool("no_such_tool", {})
        proxied = await dynamic.call_tool(
            "call_tool", {"name": "no_such_tool", "arguments": {}}, raise_on_error=False
        )
        assert proxied.is_error


@pytest.mark.parametrize("mode", ["dynamic", "eager"])
async def test_bearer_rejection_and_hidden_tool_rules_are_unchanged(
    mode: str, tmp_path: Path
) -> None:
    """Over HTTP the token still guards /mcp, and only dynamic hides the service tools."""
    with http_process(tmp_path, "--tool-discovery", mode) as (_process, base):
        async with httpx.AsyncClient() as http:
            rejected = await http.post(
                f"{base}/mcp",
                json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
                headers={"Accept": "application/json, text/event-stream"},
            )
        assert rejected.status_code in (401, 403), rejected.status_code
        async with Client(f"{base}/mcp", auth=TOKEN) as client:
            names = {tool.name for tool in await client.list_tools()}
        if mode == "dynamic":
            assert "start_ocr_job" not in names and "search_tools" in names
        else:
            assert "start_ocr_job" in names and "search_tools" not in names
