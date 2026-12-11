"""Protocol-level contract tests for the six typed tools (phase 02).

The reply-payload parity guard (R6) replays ``tests/contract_fixtures.capture`` — the same
scenarios that recorded ``tests/fixtures/replies.json`` *before* the typed-model change — and
compares the canonical payloads. The discovery, schema-validation and error-matrix cases follow.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import httpx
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

from .contract_fixtures import RECORD_TMP, capture
from .fakes import make_pages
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
