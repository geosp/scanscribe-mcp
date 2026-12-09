---
title: Upgrade scanscribe to v0.3.0 and offer the Docling engine
status: in-progress
created: 2026-12-09
updated: 2026-12-09
design_review: { status: passed, rounds: 1, last: 2026-12-09 }
approved: 2026-12-09
adr_review: null
---

# Upgrade scanscribe to v0.3.0 and offer the Docling engine

## Summary

scanscribe `v0.3.0` adds a second engine, Docling, that reads whole pages, columns included, into
headings, paragraphs and tables, and can write Markdown. `study-book-chapter` gets far better input
from that Markdown than from Paddle's flat lines. This plan bumps the pin (Paddle unchanged) and
adds a `docling` install option that can't sit beside Paddle's. A server set to
`SCANSCRIBE_MCP_ENGINE=docling` runs every job with Docling (D1). Each job asks for `text` or
`markdown` (D2), and finished jobs list the pages Docling cut off or couldn't read (D6). Paddle
servers accept only `text`. A second compose file builds a Docling image whose weights stay on the
existing `models` volume (D3).

```mermaid
flowchart LR
  E{SCANSCRIBE_MCP_ENGINE} -->|paddle, default| P[load_engine → ocr_source]
  E -->|docling| D[load_document_engine → extract_source]
```

Main risks: Docling needs an NVIDIA GPU with a recent driver, and PyTorch's packages need a
licence decision before CI passes.

## Why

Paddle reads two-column pages straight across and returns flat lines, so `study-book-chapter`
(a Skill Central skill that turns a chapter into a study guide) has to rebuild headings and tables.
scanscribe `v0.3.0` (geosp/scanscribe#19) ships Docling with a semver-stable API, and Paddle's
output there is byte-identical to `v0.2.0`, so the bump alone is safe.

## What changes

- The scanscribe pin moves to `v0.3.0`; a new `docling` extra joins `cpu` and `gpu`.
- A server setting chooses the engine; `start_ocr_job` gains `format`.
- Job status and results list Docling's flagged pages.
- Server instructions and tool descriptions follow the engine.
- AGENTS.md's engine constraints, the decision log and CI's licence list are updated.
- `docker-compose.docling.yml` and a build argument build and run a Docling image.

### Non-goals

- Both engines in one environment: Paddle and PyTorch each bring their own CUDA libraries.
- Choosing the engine per job (D1).
- JSON and HTML output: no tool asks for them yet.
- Docling on CPU or outside Linux: scanscribe doesn't support it.
- Scoring Docling on real scanned pages.

## Terms

- **Paddle**: scanscribe's default PaddleOCR engine, as used today; reads a page into lines.
- **Docling**: scanscribe's Granite Docling V2 500M engine, run with PyTorch on an NVIDIA GPU.
- **Extra**: an optional dependency set (`cpu`, `gpu`, `docling`); uv's `conflicts` rule forbids pairs.
- **Page markers**: each page starts with `--- Page N ---` in text, `<!-- page N -->` in Markdown.
- **scanscribe calls**: `load_engine` / `load_document_engine` load an engine; `ocr_source` /
  `extract_source` read an opened input (Docling's returns a `DocumentResult`, one `PageResult`
  per page); `export_document` writes a `DocumentResult` as text or Markdown.
- **`on_page`**: the progress callback scanscribe calls as it reaches each page. This server uses
  it to record progress, to cancel (it raises) and to restart the watchdog's clock.
- **Watchdog**: a thread that fails the running job and stops the server once the time since the
  last `on_page` call passes `SCANSCRIBE_MCP_PAGE_TIMEOUT_S` (default 600 s).
- **Batch**: the up to 4 pages Docling reads in one go.
- **Flagged page**: a Docling page marked `truncated` (it hit the model's output token cap; text
  may be incomplete) or `decode_error` (the output couldn't be read; the page is empty).
- **Manual check**: the project's record of a run on real hardware, in
  `docs/demos/<date>-<slug>/README.md`, using self-made test pages, never book pages.

## Requirements

### R1 · Paddle behaves as before

After the bump, a Paddle server's tools, results and errors are unchanged.
- **Given** the existing tool, result and job tests, **when** they run on `v0.3.0`, **then** they pass unchanged.

### R2 · One engine build per environment

The `docling` extra must never install beside `cpu` or `gpu`.
- **Given** `uv sync --extra docling --extra gpu`, **when** it runs, **then** uv refuses it.

### R3 · A Docling server reads with Docling

With `SCANSCRIBE_MCP_ENGINE=docling`, every job reads its pages with `extract_source`.
- **Given** a Docling server with a fake document engine, **when** a job runs, **then** the fake engine read its pages.

### R4 · The Docling engine loads once

A Docling server loads its engine at the first job and reuses it until an engine error drops it.
- **Given** a Docling server, **when** two jobs run, **then** the document-engine factory was called once.
- **Given** the engine raised during a job, **when** the next job runs, **then** the factory is called again.

### R5 · A job picks text or Markdown

`start_ocr_job` accepts `format` `text` (default) or `markdown`; a Docling job's whole result equals `export_document` in that format.
- **Given** a Docling server, **when** a job with `format=markdown` succeeds, **then** `get_ocr_result` returns `export_document(result, "markdown")`.
- **Given** a Docling Markdown result, **when** pages 2 to 3 are asked for, **then** the reply holds those pages' blocks, marked `<!-- page 2 -->` and `<!-- page 3 -->`.

### R6 · Paddle accepts only text

A Paddle server refuses any `format` but `text`.
- **Given** a Paddle server, **when** a job asks for `markdown`, **then** `start_ocr_job` refuses it, naming the engine.

### R7 · Docling refuses columns

A Docling server refuses `columns` above 1, because Docling reads the columns itself.
- **Given** a Docling server, **when** a job asks for `columns=2`, **then** `start_ocr_job` refuses it.

### R8 · Docling refuses a language

A Docling server refuses an explicit `lang`, because Docling takes none.
- **Given** a Docling server, **when** a job asks for `lang=en`, **then** `start_ocr_job` refuses it.

### R9 · Flagged pages are reported

A finished Docling job lists its flagged pages in `get_ocr_job` and `get_ocr_result`.
- **Given** a fake engine flags page 2 truncated and page 3 undecodable, **when** the job succeeds, **then** both tools report `truncated_pages: [2]` and `unreadable_pages: [3]`.

### R10 · The watchdog times a batch

On a Docling server the page timeout applies to one batch, and its error names the batch.
- **Given** a fake batch that outlasts the timeout, **when** the watchdog runs, **then** the job fails with a message naming the pages of that batch.

### R11 · A cancel stops after the batch

A cancelled Docling job reads no batch after the one in progress.
- **Given** a running Docling job, **when** it is cancelled, **then** no later batch is read and the job ends `cancelled`.

### R12 · A missing Docling install stops the server

A server set to `docling` without the `docling` extra refuses to start, with one line naming the extra.
- **Given** `SCANSCRIBE_MCP_ENGINE=docling`, no injected factory and no `docling` extra, **when** the server starts, **then** it exits with that line.

### R13 · No GPU fails the job, not the server

On a Docling server with no usable NVIDIA GPU, each job fails with scanscribe's own message.
- **Given** a factory that raises scanscribe's no-GPU `InputError`, **when** a job runs, **then** it fails with that message and the server keeps running.

### R14 · Model weights stay on the models volume

In Docker, Docling's weights are kept under `/cache/huggingface` on the `models` volume.
- **Given** the Docling compose files, **when** `docker compose config` runs, **then** `HF_HOME` is `/cache/huggingface` and `/cache` is the `models` volume.

### R15 · A cached container runs offline

With its weights cached, the Docling container runs jobs with `HF_HUB_OFFLINE=1`.
- **Given** the manual check after a first online job, **when** a job runs with `HF_HUB_OFFLINE=1`, **then** it succeeds.

### R16 · The Docling image runs on the GPU

The Docling image builds and reads pages on an NVIDIA GPU.
- **Given** the manual check on self-made pages, **when** a Markdown job runs, **then** the record names the GPU, driver and result.

### R17 · Tests never load an engine stack

The tests use fake engines only and never import Paddle, PyTorch, Transformers or docling-core.
- **Given** the test session, **when** it ends, **then** none of `paddle`, `paddleocr`, `torch`, `torchvision`, `transformers`, `docling_core` is in `sys.modules`.

## Decisions

### D1 · The engine is a server setting

`SCANSCRIBE_MCP_ENGINE=paddle|docling` (default `paddle`). One environment holds one engine, so a
per-job choice would only ever have one valid value. With `docling`, the start-up check (R12)
uses `importlib.util.find_spec`, so nothing is imported (R17), and is skipped when a factory is
injected. `paddle` gets no new check (R1). A Docling server refuses `DEFAULT_COLUMNS` above 1 at
start. Rejected: an `engine` argument on `start_ocr_job` (misleading; two CUDA stacks).

### D2 · The format is chosen at start; results are kept as page blocks

`start_ocr_job` takes `format`. When a job ends, the worker renders each page into its block
(`--- Page N ---` text, or `<!-- page N -->` Markdown) and the job keeps the list of strings.
Whole results, page ranges, `output_path` and the stored `ocr-<id>.txt|md` all come from those
blocks, through the existing range code. `jobs.py` stays free of scanscribe types. Rejected:
`format` on `get_ocr_result` (several stored documents per job); keeping the `DocumentResult`
(ties jobs.py to scanscribe). Details: notes.md#d2

### D3 · One Dockerfile, a build argument, a second compose file

The Dockerfile takes `ARG EXTRA=gpu`. `docker-compose.docling.yml` overrides it to `docling`, tags
`scanscribe-mcp:docling`, and sets `SCANSCRIBE_MCP_ENGINE=docling` and `HF_HOME=/cache/huggingface`,
on the `models` volume. It passes `HF_HUB_OFFLINE` through when set. The `gpu:0` device default
suits both engines (notes.md#sources). Rejected: a second Dockerfile (duplicates the pinned bases);
a compose profile (both services would start and share a port).

### D4 · Watchdog and cancel work per batch, unchanged

`extract_source` calls `on_page` for each page as it joins a batch, then reads the batch with no
call. So the time between two calls, which the watchdog measures, is one batch, about 90 s at
worst on an RTX 3060, well under 600 s. A cancel raised from `on_page` is seen before the next
batch. Only the watchdog's message changes, to name the batch. Rejected: a separate Docling
timeout setting. Details: notes.md#d4

### D5 · A second injected factory for the document engine

`ScanscribeMCPService` takes `document_engine_factory` beside `engine_factory`, defaulting to
`load_document_engine`, so tests inject a fake (ADR-0001's pattern). The worker caches the
Docling engine without a language key and drops it after an engine error, as Paddle's is. Docling
jobs report no `lang` or `columns` in replies, logs or `meta.json`. Rejected: one factory with an
engine argument (mixes two signatures).

### D6 · Flagged pages are two lists on the job

After `extract_source`, the worker reads each `PageResult`'s `truncated` and `decode_error` and
stores their page numbers. `get_ocr_job` and `get_ocr_result` return them as `truncated_pages`
and `unreadable_pages`; Paddle jobs leave both out. Rejected: failing the job (the other pages
are still good).

## Assumptions

- A Markdown result inline counts against `SCANSCRIBE_MCP_MAX_INLINE_CHARS` like text.
- Paddle's apt libraries in the image are harmless for Docling; the manual check shows gaps.

## Risks

- PyTorch's CUDA 13.2 builds need a newer NVIDIA driver than Paddle's CUDA 12.6 builds → README
  states the minimum; the manual check records the driver.
- PyTorch, Triton and NVIDIA's CUDA 13 packages fail CI's licence check → the owner decides their
  exemptions in the decision log before the phase 01 PR (task 1.2).
- A page at the token cap returns little text → reported as flagged (R9), not hidden.

## Rollout & rollback

Paddle servers need only a rebuild or `uv sync`. Docling is opt-in: start with both compose files,
after running jobs finish, since switching recreates the container and drops in-memory jobs and
links. Rollback: start with `docker-compose.yml` alone; remove the ~1.2 GB weights per the README.

## Open questions

- None

## Impact

- Packages / directories: `pyproject.toml`, `uv.lock`, `.github/workflows/ci.yml`, `AGENTS.md`, `docs/decision-log.md`, `docs/ARCHITECTURE.md`, `src/scanscribe_mcp/` (config, service, server, ocr_service, jobs, results, documents, the start and result tools), `tests/`, `Dockerfile`, `docker-compose.docling.yml`, `README.md`
- Data: the `models` volume gains `/cache/huggingface` (~1.2 GB); the store gains `.md` results
- Jobs / APIs: `start_ocr_job` (`format`), `get_ocr_job` and `get_ocr_result` (flagged pages)

## Links

- Issue #14: this work. Its acceptance criteria list JSON and HTML, which this plan drops (Non-goals).
- geosp/scanscribe#19: adds Docling to scanscribe `v0.3.0`.
- ADR-0001 (one worker, injected engine factory) and ADR-0003 (Docker with the `gpu` extra): D5
  and D3 extend them; record each extension in a new ADR at close.

## Phases

| Phase | Title | Status | Tasks |
| --- | --- | --- | --- |
| 01 | Pin bump and Docling in the server | impl-reviewed | 11/11 |
| 02 | Docling image and GPU check | approved | 0/4 |

## Decision log
