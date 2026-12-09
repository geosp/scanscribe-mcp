---
phase: 1
title: Pin bump and Docling in the server
status: draft
branch: null
base: null
delivers: [R1, R2, R3, R4, R5, R6, R7, R10]
design_review: { status: changes-requested, rounds: 1, last: 2026-12-09 }
impl_review: { status: none, rounds: 0, last: null }
approved: null
---

# Phase 01 · Pin bump and Docling in the server

## Goal

The server runs on scanscribe `v0.3.0`, Paddle as before, and a Docling server runs jobs in any
of the four formats with fake engines in the tests.

## Tasks

### 1. Dependencies

- [ ] 1.1 Pin `v0.3.0` in the base dependency and `cpu`/`gpu`; add the `docling` extra and the three-extra `conflicts` rule; relock with `uvx --from uv==0.13.5 uv lock` (R1, R2). Verify: full test suite passes unchanged; `uv sync --extra docling --extra gpu --dry-run` is refused.

### 2. Engine choice and format

- [ ] 2.1 Add `SCANSCRIBE_MCP_ENGINE` to the config and pick the factory in `service.py`; refuse to start when the extra is missing (D1, R3). Verify: config tests; a missing-extra start fails with one clear line.
- [ ] 2.2 Add `format` to `start_ocr_job` and the job options; refuse non-`text` on Paddle and `columns>1` or `lang` on Docling (R4, R5, D2). Verify: tool tests for each refusal.
- [ ] 2.3 Run Docling jobs through `extract_source`, keep the `DocumentResult`, export it for results, page ranges, `output_path` and the store (R3, R4, D2, notes.md#d2). Verify: tests per format and for a page range.
- [ ] 2.4 Report flagged pages in `get_ocr_job` and `get_ocr_result` (R6). Verify: test with a fake engine flagging pages.
- [ ] 2.5 Check that cancel and the watchdog act per batch (R7, D4). Verify: cancel test with a fake batch engine; no later batch read.

### 3. Tests and docs

- [ ] 3.1 Add a fake document engine to `tests/fakes.py` and extend `paddle_guard.py` to `torch`, `transformers`, `docling_core` (R10). Verify: guard test fails a session that imports one.
- [ ] 3.2 README: `SCANSCRIBE_MCP_ENGINE`, `format`, flagged pages, Docling's limits and batch timing. Verify: `uv run pytest tests/test_docs.py` and all checks in AGENTS.md pass.
