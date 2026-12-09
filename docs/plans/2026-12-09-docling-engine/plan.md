---
title: Upgrade scanscribe to v0.3.0 and offer the Docling engine
status: draft
created: 2026-12-09
updated: 2026-12-09
design_review: { status: changes-requested, rounds: 1, last: 2026-12-09 }
approved: null
adr_review: null
---

# Upgrade scanscribe to v0.3.0 and offer the Docling engine

## Summary

scanscribe `v0.3.0` adds a second engine, Granite Docling, that reads whole pages into structure
and writes Markdown, JSON or HTML as well as page-marked text. Study tools get far better input
from its Markdown, especially on two-column pages. This plan bumps the pin (Paddle unchanged),
adds a `docling` extra, and lets a server run Docling when `SCANSCRIBE_MCP_ENGINE=docling` (D1).
A job then picks its output `format` (D2). A second compose file builds a Docling image whose
model weights live on the existing `models` volume (D3).

```mermaid
flowchart LR
  E{SCANSCRIBE_MCP_ENGINE} -->|paddle, default| P[load_engine → ocr_source → format_pages]
  E -->|docling| D[load_document_engine → extract_source → export_document]
```

Main risk: Docling is GPU-only and slow on hard pages; the server refuses what it can't do (R5)
and the watchdog's budget covers a whole batch (R7).

## Why

Paddle reads two-column pages straight across and gives flat lines; `study-book-chapter` has to
rebuild headings and tables from them. scanscribe `v0.3.0` (geosp/scanscribe#19) ships Docling as
a supported engine with a semver-stable API, so this server can offer it now. Paddle output is
byte-identical in `v0.3.0`, so the bump alone is safe.

## What changes

- The scanscribe pin moves to `v0.3.0` in the base dependency and the `cpu` and `gpu` extras.
- A new `docling` extra and a three-extra `conflicts` rule.
- A server setting chooses the engine; `start_ocr_job` gains `format`.
- Job status and results name the pages Docling flagged.
- `docker-compose.docling.yml` and a build argument build and run a Docling image.

### Non-goals

- Both engines in one server or one environment: Paddle and PyTorch bring their own CUDA stacks.
- Choosing the engine per job (D1).
- Docling on CPU or outside Linux: scanscribe doesn't support it.
- Scoring Docling on real scanned pages.

## Terms

- **Docling**: scanscribe's `docling` engine, Granite Docling V2 500M run locally with PyTorch.
- **Paddle**: scanscribe's default PaddleOCR engine, as used today.
- **Flagged page**: a Docling page with `truncated` (hit the token cap) or `decode_error` (output
  unreadable, page empty).
- **Batch**: the up to 4 pages Docling reads in one go.

## Requirements

### R1 · Paddle behaves as before

After the bump, a Paddle server's tools, results and errors are unchanged.
- **Given** the existing test suite, **when** it runs on `v0.3.0`, **then** it passes without edits to existing tests.

### R2 · One engine build per environment

The `docling` extra must never install beside `cpu` or `gpu`.
- **Given** `uv sync --extra docling --extra gpu`, **when** it runs, **then** uv refuses it.

### R3 · A Docling server runs jobs with Docling

With `SCANSCRIBE_MCP_ENGINE=docling`, jobs load `load_document_engine` once per process and read pages with `extract_source`.
- **Given** a Docling server, **when** two jobs run, **then** the engine factory was called once.

### R4 · A job picks its output format

`start_ocr_job` accepts `format`: `text` (default), `markdown`, `json` or `html`; a Paddle server accepts only `text`.
- **Given** a Docling server, **when** a job starts with `format=markdown`, **then** `get_ocr_result` returns `export_document`'s Markdown.
- **Given** a Paddle server, **when** a job asks for `markdown`, **then** `start_ocr_job` refuses it, naming the engine.
- **Given** a Docling result, **when** a page range is asked for, **then** it holds only those pages, with their own numbers.

### R5 · Docling refuses what it can't do

A Docling server refuses `columns` above 1 and any explicit `lang` before queueing the job.
- **Given** a Docling server, **when** a job asks for `columns=2` or `lang=en`, **then** `start_ocr_job` refuses it.

### R6 · Flagged pages are reported

A finished Docling job lists its truncated and undecodable page numbers in `get_ocr_job` and `get_ocr_result`.
- **Given** a fake engine flags page 2 truncated, **when** the job succeeds, **then** both tools report page 2 as truncated.

### R7 · Timeouts and cancels work per batch

With Docling, `SCANSCRIBE_MCP_PAGE_TIMEOUT_S` times one batch and a cancel stops after the batch being read.
- **Given** a running Docling job, **when** it is cancelled, **then** no later batch is read and the job ends `cancelled`.

### R8 · Model weights persist on the models volume

In Docker, Docling's weights are cached on the `models` volume, so the container needs no network after the first download.
- **Given** a cached model and `HF_HUB_OFFLINE=1`, **when** a job runs, **then** it succeeds.

### R9 · The Docling image runs on the GPU

`docker-compose.docling.yml` builds and runs a Docling image on an NVIDIA GPU.
- **Given** the manual check, **when** it runs on self-made pages, **then** its device and outcome are recorded in `reviews.md`, without book text.

### R10 · Tests never load an engine stack

The tests use fake engines only and never import PyTorch, Transformers or docling-core; CI is unchanged.
- **Given** the test session, **when** it ends, **then** none of `torch`, `transformers`, `docling_core` is in `sys.modules`.

## Decisions

### D1 · The engine is a server setting

`SCANSCRIBE_MCP_ENGINE=paddle|docling` (default `paddle`), checked at start: the server refuses
to start if the chosen engine's extra isn't installed. One environment holds one engine anyway,
so a per-job choice would only ever have one valid value. Rejected: a `start_ocr_job` `engine`
argument (misleading, and it would mean loading two CUDA stacks).

### D2 · The format is chosen when the job starts

`start_ocr_job` takes `format`; the job keeps the `DocumentResult` and exports it in that format
for `get_ocr_result`, `output_path` and the HTTP store (`ocr-<id>.txt|md|json|html`). Rejected:
`format` on `get_ocr_result` (one job would map to several stored documents).
Details: notes.md#d2

### D3 · One Dockerfile, a build argument, a second compose file

The Dockerfile takes `ARG EXTRA=gpu`; `docker-compose.docling.yml` overrides it to `docling`,
tags `scanscribe-mcp:docling`, sets `SCANSCRIBE_MCP_ENGINE=docling` and `HF_HOME=/cache/huggingface`.
Rejected: a second Dockerfile (duplicates the pinned bases and user setup); a compose profile
(both services would start under it and share a port).

### D4 · Reuse the existing watchdog and cancel paths

`extract_source` calls `on_page` as pages join a batch, so the existing progress, cancel and
watchdog code works unchanged; only the README explains the batch timing. Rejected: a separate
Docling timeout setting (600 s already covers ~90 s batches). Details: notes.md#d4

## Assumptions

- The `json` format returned inline counts against `SCANSCRIBE_MCP_MAX_INLINE_CHARS` like text.
- The libraries Paddle needs in the image (`libgomp1`, `libgl1`, `libglib2.0-0`) are harmless in
  the Docling image; the manual check confirms nothing else is missing.

## Risks

- The PyTorch CUDA 13.2 wheels need a newer host driver than cu126 → README states it; the manual check records the driver.
- The lock grows by PyTorch's wheels → CI syncs without extras, so CI time is unchanged (R10).
- A page at the token cap returns little text → reported as flagged (R6), not hidden.

## Rollout & rollback

Paddle servers need only the new image or `uv sync`; nothing changes for them. Docling is opt-in
through its compose file. Rollback: run the Paddle compose file again; revert the pin if needed.

## Open questions

- None

## Impact

- Packages / directories: `pyproject.toml`, `uv.lock`, `src/scanscribe_mcp/` (config, ocr_service, jobs, start and result tools), `tests/`, `Dockerfile`, `docker-compose.docling.yml`, `README.md`
- Data: the `models` volume gains `/cache/huggingface` (~1.2 GB)
- Jobs / APIs: `start_ocr_job` (`format`), `get_ocr_job` and `get_ocr_result` (flagged pages)

## Links

- Issue #14 — this work and its acceptance criteria.
- geosp/scanscribe#19 — adds Docling to scanscribe `v0.3.0`.
- ADR-0001 — one OCR worker per process with an injected engine factory; Docling reuses it.
- ADR-0003 — Docker on `python:3.12-slim` with GPU wheels; D3 extends it to PyTorch.

## Phases

| Phase | Title | Status | Tasks |
| --- | --- | --- | --- |
| 01 | Pin bump and Docling in the server | draft | 0/8 |
| 02 | Docling image and GPU check | draft | 0/4 |

## Decision log
