"""Protocol-level contract tests for the six typed tools (phase 02).

The reply-payload parity guard (R6) replays ``tests/contract_fixtures.capture`` — the same
scenarios that recorded ``tests/fixtures/replies.json`` *before* the typed-model change — and
compares the canonical payloads. The discovery, schema-validation and error-matrix cases follow.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from .contract_fixtures import RECORD_TMP, capture

GOLD = Path(__file__).resolve().parent / "fixtures" / "replies.json"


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
