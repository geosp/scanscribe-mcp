"""Protocol-level contract tests for the six typed tools (phase 02).

The reply-payload parity guard (R6) replays ``tests/contract_fixtures.capture`` — the same
scenarios that recorded ``tests/fixtures/replies.json`` *before* the typed-model change — and
compares the canonical payloads. The discovery, schema-validation and error-matrix cases follow.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from scanscribe_mcp.models import (
    INPUT_KINDS,
    JobReply,
    OcrResultReply,
    UploadLinkReply,
    UploadStatusReply,
)
from scanscribe_mcp.uploads import IMAGES, PDF, ZIP

from .contract_fixtures import RECORD_TMP, capture
from .service_helpers import stdio_client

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
