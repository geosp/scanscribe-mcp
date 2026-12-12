"""Record the six tools' replies as normalized fixtures, and replay them for the parity check.

The parity guard (R6) needs today's payloads captured *before* the typed-model change and compared
against it *after*. This module drives the fake-engine server through the same in-process client
the tool tests use, one case per reply shape and engine edge case, and reduces each result to a
canonical string: every content block's text and the structured fields, with volatile values masked
(job, upload and document ids, the upload token, and seconds). Key sets and block structure come
through unchanged; the masking hides only what differs run to run.

    uv run python -m tests.contract_fixtures --write    # (re)record tests/fixtures/replies.json

``capture()`` runs the same scenarios against whatever the tools build, so the parity test compares
the recording made before the change to the same recording made after it.
"""

from __future__ import annotations

import asyncio
import json
import re
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastmcp import Client
from mcp_service_kit import BaseServerConfig

from scanscribe_mcp.config import AppConfig, ScanscribeMcpConfig
from scanscribe_mcp.server import ScanscribeMCPServer
from scanscribe_mcp.service import ScanscribeMCPService

from . import discovery
from .fakes import FakeDocumentEngineFactory, FakeEngineFactory, make_pages
from .http_helpers import http_server, new_link, png, send

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "replies.json"
# The goldens embed this working directory in file paths (output_path, error text), so the parity
# test replays capture() at the same fixed path for a byte-for-byte comparison. It is synthetic:
# generated images and the fake engine's output, never book material.
RECORD_TMP = Path("/tmp/kilo/contract_fixtures")

ID_KEYS = {"job_id", "upload_id", "document", "id"}
SECOND_KEYS = {"queued_seconds", "run_seconds", "page_seconds"}
TEXT_KEYS = {"message", "url", "upload_url"}

_HEX32 = re.compile(r"[0-9a-f]{32}")
_SECONDS = re.compile(r"\d+\.\d+ s on this page")
_UPLOAD_TOKEN = re.compile(r"(/upload/)[A-Za-z0-9_-]{16,}")


def mask_text(text: str) -> str:
    """Hide ids, the upload token and per-run seconds in a block's or message's text."""
    text = _HEX32.sub("<id>", text)
    text = _SECONDS.sub("<seconds> s on this page", text)
    return _UPLOAD_TOKEN.sub(r"\1<token>", text)


def mask_structured(value: Any, key: str | None = None) -> Any:
    if key in ID_KEYS and isinstance(value, str):
        return "<id>"
    if key in SECOND_KEYS:
        return "<seconds>"
    if key == "files" and isinstance(value, list):
        return [mask_structured(item, key) for item in value]
    if isinstance(value, dict):
        return {k: mask_structured(v, k) for k, v in value.items()}
    if isinstance(value, list):
        return [mask_structured(v) for v in value]
    if key in TEXT_KEYS and isinstance(value, str):
        return mask_text(value)
    return value


def normalize(result: Any) -> str:
    """A tool result as a canonical, order-independent, volatile-free string."""
    blocks = [mask_text(block.text) for block in result.content]
    structured = mask_structured(result.structured_content)
    return json.dumps(
        {"blocks": blocks, "structured": structured}, sort_keys=True, ensure_ascii=False
    )


async def call(client: Client[Any], tool: str, **arguments: Any) -> Any:
    return await client.call_tool(tool, arguments)


@asynccontextmanager
async def inproc(
    factory: FakeEngineFactory | None = None,
    document_factory: FakeDocumentEngineFactory | None = None,
    **ocr: Any,
) -> Any:
    """An in-process stdio server with fake engines: yields (service, client)."""
    config = AppConfig(
        server=BaseServerConfig(tool_discovery=discovery.mode),
        ocr=ScanscribeMcpConfig(**ocr),
    )
    service = ScanscribeMCPService(config, factory or FakeEngineFactory(), document_factory)
    server = ScanscribeMCPServer(config.server, service)
    service.initialize()
    client: Client[Any] = Client(server.create_mcp_app())
    await client.__aenter__()
    try:
        yield service, client
    finally:
        await client.__aexit__(None, None, None)
        service.cleanup()


async def run_to_done(client: Client[Any], folder: Path, **start: Any) -> str:
    started = await call(client, "start_ocr_job", input_path=str(folder), **start)
    job_id: str = started.structured_content["job_id"]
    await call(client, "get_ocr_job", job_id=job_id, wait_s=30)
    return job_id


async def _paddle_stdio(cases: dict[str, str], tmp: Path) -> None:
    folder = make_pages(tmp / "pages", 2)

    # start: a folder input reports page_images.
    async with inproc() as (_s, client):
        started = await call(client, "start_ocr_job", input_path=str(make_pages(tmp / "s", 3)))
        cases["paddle_start"] = normalize(started)
        await call(client, "get_ocr_job", job_id=started.structured_content["job_id"], wait_s=30)

    # succeeded job, plus a small inline result and its write reply, plus a cancelled and a
    # finished cancel.
    async with inproc() as (_s, client):
        job_id = await run_to_done(client, folder)
        cases["paddle_succeeded"] = normalize(await call(client, "get_ocr_job", job_id=job_id))
        cases["paddle_result_inline"] = normalize(
            await call(client, "get_ocr_result", job_id=job_id)
        )
        out = tmp / "out.txt"
        cases["paddle_result_write"] = normalize(
            await call(client, "get_ocr_result", job_id=job_id, output_path=str(out))
        )
        cases["paddle_cancel_finished"] = normalize(
            await call(client, "cancel_ocr_job", job_id=job_id)
        )

    # running: hold the first page so the reply carries step, page, total, page_seconds, device.
    gate = threading.Event()
    held = FakeEngineFactory(hooks={1: lambda: gate.wait(30) and None})
    async with inproc(held) as (_service, client):
        started = await call(client, "start_ocr_job", input_path=str(make_pages(tmp / "r2", 6)))
        job_id = started.structured_content["job_id"]
        await _wait_running(client, job_id)
        cases["paddle_running"] = normalize(await call(client, "get_ocr_job", job_id=job_id))
        gate.set()

    # queued: a first job stuck loading the engine leaves the second queued (queued_seconds).
    load = threading.Event()
    busy = FakeEngineFactory(on_load=lambda: load.wait(30) and None)
    async with inproc(busy, max_queued=5) as (_service, client):
        await call(client, "start_ocr_job", input_path=str(make_pages(tmp / "q1", 1)))
        second = (
            await call(client, "start_ocr_job", input_path=str(make_pages(tmp / "q2", 1)))
        ).structured_content["job_id"]
        await _wait_state(client, second, "queued")
        cases["paddle_queued"] = normalize(await call(client, "get_ocr_job", job_id=second))
        cases["paddle_cancel_queued"] = normalize(
            await call(client, "cancel_ocr_job", job_id=second)
        )
        load.set()

    # a range cut at the limit names next_first_page, an over-limit whole result has no text, and a
    # single over-limit page reports it too.
    big = FakeEngineFactory(lines_per_page=20)
    async with inproc(big, max_inline_chars=2000) as (_s, client):
        job_id = await run_to_done(client, make_pages(tmp / "big", 30))
        cases["paddle_result_cut"] = normalize(
            await call(client, "get_ocr_result", job_id=job_id, first_page=5, last_page=30)
        )
        cases["paddle_result_over"] = normalize(await call(client, "get_ocr_result", job_id=job_id))

    async with inproc(FakeEngineFactory(lines_per_page=20), max_inline_chars=100) as (_s, client):
        job_id = await run_to_done(client, make_pages(tmp / "one", 3))
        cases["paddle_result_long_page"] = normalize(
            await call(client, "get_ocr_result", job_id=job_id, first_page=2, last_page=3)
        )

    # a failed job carries an error.
    async with inproc() as (_s, client):
        broken = make_pages(tmp / "bad", 1)
        (broken / "p1.png").write_bytes(b"broken")
        job_id = (await call(client, "start_ocr_job", input_path=str(broken))).structured_content[
            "job_id"
        ]
        cases["paddle_failed"] = normalize(
            await call(client, "get_ocr_job", job_id=job_id, wait_s=30)
        )


async def _docling_stdio(cases: dict[str, str], tmp: Path) -> None:
    def doc() -> FakeDocumentEngineFactory:
        return FakeDocumentEngineFactory(truncated=frozenset({2}), unreadable=frozenset({3}))

    folder = make_pages(tmp / "d", 4)

    async with inproc(document_factory=doc(), engine="docling") as (_s, client):
        cases["docling_start"] = normalize(
            await call(client, "start_ocr_job", input_path=str(make_pages(tmp / "ds", 2)))
        )
    async with inproc(document_factory=doc(), engine="docling") as (_s, client):
        job_id = await run_to_done(client, folder)
        cases["docling_succeeded"] = normalize(await call(client, "get_ocr_job", job_id=job_id))
        cases["docling_result"] = normalize(await call(client, "get_ocr_result", job_id=job_id))

    # a JSON job carries the schema URI; cut it at the limit so it reports next_first_page inline.
    async with inproc(
        document_factory=FakeDocumentEngineFactory(), engine="docling", max_inline_chars=200
    ) as (
        _s,
        client,
    ):
        job_id = await run_to_done(client, make_pages(tmp / "dj", 4), format="json")
        cases["docling_result_json"] = normalize(
            await call(client, "get_ocr_result", job_id=job_id)
        )


async def _paddle_http(cases: dict[str, str], tmp: Path) -> None:
    async with http_server(tmp / "link", upload_link_max_active=50) as s:
        cases["http_upload_link"] = normalize(await call(s.mcp, "create_upload_link"))

    async with http_server(tmp / "empty") as s:
        url, upload_id = await new_link(s, max_files=3)
        cases["http_status_empty"] = normalize(
            await call(s.mcp, "check_upload", upload_id=upload_id)
        )
        await send(s, url, ("p2.png", png(2)), ("p1.png", png(1)))
        cases["http_status_files"] = normalize(
            await call(s.mcp, "check_upload", upload_id=upload_id)
        )

    async with http_server(tmp / "job") as s:
        url, upload_id = await new_link(s)
        await send(s, url, ("p1.png", png(1)), ("p2.png", png(2)))
        started = await call(s.mcp, "start_ocr_job", upload_id=upload_id)
        cases["http_start"] = normalize(started)
        job_id = started.structured_content["job_id"]
        await call(s.mcp, "get_ocr_job", job_id=job_id, wait_s=30)
        cases["http_succeeded"] = normalize(await call(s.mcp, "get_ocr_job", job_id=job_id))
        cases["http_result"] = normalize(await call(s.mcp, "get_ocr_result", job_id=job_id))

    # a whole result over the inline limit still links the stored artifact with no inline text.
    async with http_server(
        tmp / "over", FakeEngineFactory(lines_per_page=20), max_inline_chars=2000
    ) as s:
        url, upload_id = await new_link(s)
        await send(s, url, *[(f"p{n}.png", png(n)) for n in range(1, 21)])
        job_id = (await call(s.mcp, "start_ocr_job", upload_id=upload_id)).structured_content[
            "job_id"
        ]
        await call(s.mcp, "get_ocr_job", job_id=job_id, wait_s=30)
        cases["http_result_over"] = normalize(await call(s.mcp, "get_ocr_result", job_id=job_id))


async def _docling_http(cases: dict[str, str], tmp: Path) -> None:
    async with http_server(
        tmp / "dj",
        document_factory=FakeDocumentEngineFactory(),
        engine="docling",
        max_inline_chars=200,
    ) as s:
        url, upload_id = await new_link(s)
        await send(s, url, ("p1.png", png(1)), ("p2.png", png(2)))
        job_id = (
            await call(s.mcp, "start_ocr_job", upload_id=upload_id, format="json")
        ).structured_content["job_id"]
        await call(s.mcp, "get_ocr_job", job_id=job_id, wait_s=30)
        cases["http_result_json"] = normalize(await call(s.mcp, "get_ocr_result", job_id=job_id))


async def _wait_state(client: Client[Any], job_id: str, state: str) -> None:

    for _ in range(2000):
        status = (await call(client, "get_ocr_job", job_id=job_id)).structured_content
        if status["state"] == state:
            return
        await asyncio.sleep(0.01)
    raise AssertionError(f"job never reached {state}")


async def _wait_running(client: Client[Any], job_id: str) -> None:

    for _ in range(2000):
        status = (await call(client, "get_ocr_job", job_id=job_id)).structured_content
        if status.get("state") == "running" and status.get("page") == 1 and "total" in status:
            return
        await asyncio.sleep(0.01)
    raise AssertionError("job never reached running page 1")


async def capture(tmp: Path) -> dict[str, str]:
    """Every reply shape as a normalized canonical string, keyed by case name."""
    cases: dict[str, str] = {}
    await _paddle_stdio(cases, tmp / "paddle")
    await _docling_stdio(cases, tmp / "docling")
    await _paddle_http(cases, tmp / "http")
    await _docling_http(cases, tmp / "doclinghttp")
    return cases


def main() -> None:
    import sys

    tmp = RECORD_TMP
    if tmp.exists():
        import shutil

        shutil.rmtree(tmp)
    cases = asyncio.run(capture(tmp))
    FIXTURES.parent.mkdir(exist_ok=True)
    if "--write" in sys.argv:
        FIXTURES.write_text(json.dumps(cases, indent=1, sort_keys=True, ensure_ascii=False) + "\n")
        print(f"wrote {len(cases)} cases to {FIXTURES}")
    else:
        print(json.dumps(cases, sort_keys=True, indent=1))


if __name__ == "__main__":
    main()
