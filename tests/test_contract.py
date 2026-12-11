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

from scanscribe_mcp.models import (
    INPUT_KINDS,
    JobReply,
    OcrResultReply,
    UploadLinkReply,
    UploadStatusReply,
)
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
