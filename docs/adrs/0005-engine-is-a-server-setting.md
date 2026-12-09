---
status: accepted
date: 2026-12-09
supersedes: null
plan: docs/plans/2026-12-09-docling-engine
---

# ADR-0005: The OCR engine is a server setting, with a second injected factory

## Context

scanscribe v0.3.0 offers two engines: PaddleOCR, which returns lines per page, and Docling, a vision-language model that reads pages in batches and returns a structured document. Each needs its own build: the `gpu`, `cpu` and `docling` extras conflict, so one environment holds exactly one engine. Docling runs only on an NVIDIA GPU under Linux. ADR-0001 still holds: one worker, one job at a time, an injected engine and a watchdog. This ADR extends it and does not replace it.

Rejected: an `engine` argument on `start_ocr_job`, because it could only ever have one valid value per server and agents would be misled by the other; one factory with an engine argument, because it would mix two signatures; a separate timeout setting for Docling.

## Decision

We will choose the engine per server with `SCANSCRIBE_MCP_ENGINE=paddle|docling` (default `paddle`), and inject the Docling engine through a second factory, `document_engine_factory`, defaulting to `scanscribe.load_document_engine`. The same worker runs both engines. For Docling, the watchdog and cancel work per batch, because scanscribe calls `on_page` as each page joins a batch.

## Consequences

- A Docling server checks at start, without importing anything, that the `docling` extra is installed, and refuses to start without it. It also refuses `SCANSCRIBE_MCP_DEFAULT_COLUMNS` above 1. A Paddle server gets no new check.
- Without a usable GPU, each Docling job fails with scanscribe's own message, and the server keeps running.
- The Docling engine is cached without a language key and dropped after an engine error, as Paddle's is. Docling jobs report no `lang` or `columns`.
- `SCANSCRIBE_MCP_PAGE_TIMEOUT_S` measures one batch on Docling (about 90 s at worst on an RTX 3060), not one page, and the watchdog's message names the batch. A cancel takes effect after the current batch.
- Tests inject fake engines through both factories (scanscribe's `OcrEngine` and `DocumentEngine` protocols), so CI never needs PaddlePaddle, PyTorch or a GPU.
- Switching engines means changing the server's setting and environment, which forgets in-memory jobs.
