---
phase: 1
title: Pin bump and Docling in the server
status: impl-reviewed
branch: feat/14-docling-engine
base: 190c809da28c6e115a1bad03dfcfd559f2caeeab
delivers: [R1, R2, R3, R4, R5, R6, R7, R8, R9, R10, R11, R12, R13, R17]
design_review: { status: passed, rounds: 1, last: 2026-12-09 }
impl_review: { status: passed, rounds: 1, last: 2026-12-09 }
approved: 2026-12-09
---

# Phase 01 · Pin bump and Docling in the server

## Goal

The server runs on scanscribe `v0.3.0`, Paddle as before, and a Docling server runs text and
Markdown jobs. Tests use fake engines only; CI still installs no extras.

## Tasks

### 1. Dependencies and project rules

- [x] 1.1 Pin `v0.3.0` in the base dependency and `cpu`/`gpu`; add the `docling` extra and the three-extra `conflicts` rule, no new index (notes.md#sources); relock with `uvx --from uv==0.13.5 uv lock` (R1, R2). Verify: the test suite passes; `uv sync --extra docling --extra gpu --dry-run` is refused.
- [x] 1.2 List the new lock entries whose licences fail CI's `licenses` job; the owner decides; add the approved exemptions to `ci.yml` and the decision to `docs/decision-log.md`. Verify: the `licenses` job passes on the PR.
- [x] 1.3 Update AGENTS.md's hard constraints (three extras; Docling GPU-only) and log the change in `docs/decision-log.md`. Verify: `uv run .agents/sync_agents.py --check`.

### 2. Engine, format and results

- [x] 2.1 Add `SCANSCRIBE_MCP_ENGINE`, the Docling start-up checks and `document_engine_factory` (D1, D5, R12). Verify: tests for the missing-extra line without importing torch, the injected-factory skip, and `DEFAULT_COLUMNS` refused.
- [x] 2.2 Add `format` to `start_ocr_job` and the job options; refuse `markdown` on Paddle, `columns>1` and `lang` on Docling; Docling jobs show no `lang` or `columns` (R6, R7, R8, D5). Verify: a tool test per refusal; a reply test.
- [x] 2.3 Run Docling jobs with `extract_source`; cache and drop the engine as Paddle's; keep per-page blocks; store `ocr-<id>.txt|md` with a `text/markdown` MIME type (R3, R4, R5, R13, D2, notes.md#d2). Verify: blocks equal `export_document` for both formats; a page-range test; a two-job and an error-reload test; a no-GPU test.
- [x] 2.4 Report `truncated_pages` and `unreadable_pages` (R9, D6). Verify: a fake engine flags pages 2 and 3; both tools report them.
- [x] 2.5 Name the batch in the watchdog message; test cancel and timeout per batch (R10, R11, D4). Verify: watchdog and cancel tests with a fake batch engine.

### 3. Agent-facing text, tests and docs

- [x] 3.1 Make the server instructions and the start and result tools' descriptions follow the engine (`lang`, `columns`, formats, page markers, batch cancel). Verify: a test per engine on `get_instructions` and the tool descriptions.
- [x] 3.2 Add a fake document engine to `tests/fakes.py`; widen the guard to `torch`, `torchvision`, `transformers`, `docling_core` and `scanscribe.docling_engine` (R17). Verify: the guard test fails a session that imports one.
- [x] 3.3 README (engine setting, `format`, flagged pages, Docling's limits, batch timing) and `docs/ARCHITECTURE.md` (the `format` input, `.md` downloads as attachments). Verify: every check in AGENTS.md passes.
