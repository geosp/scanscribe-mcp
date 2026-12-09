---
title: JSON output with its schema for Docling jobs
status: in-progress
created: 2026-12-09
updated: 2026-12-09
design_review: { status: passed, rounds: 1, last: 2026-12-09 }
approved: 2026-12-09
adr_review: null
---

# JSON output with its schema for Docling jobs

## Summary

A Docling job can now ask for `format=json`: every block with its page, reading order, kind,
text, heading level, table rows and bounding box, as scanscribe writes it. Tools downstream need
those kinds to separate running heads, page numbers and footnotes from the body, and today the
server drops them when a job ends. The worker renders each page through scanscribe's own
`export_document` on a one-page result and keeps the page objects (D1). Whole results, page
ranges and replies cut to fit are each one document wrapping the pages asked for (D2, D3). The
server publishes a strict JSON Schema as an MCP resource, and a test validates scanscribe's real
export of every block kind against it, so a format change fails at the next pin bump (D4, D5).
Paddle servers refuse `json`; text and Markdown are unchanged.

```mermaid
flowchart LR
  X[extract_source] --> P[one-page export_document per page] --> S[(job: page objects + header)]
  S --> W[wrap pages asked for] --> R[get_ocr_result · output_path · ocr-id.json]
  V[scanscribe://schemas/document-v1.json] -. validates .- W
```

Main risk: JSON is several times longer than text per page, so fewer pages fit inline (D3).

## Why

Issue #16: the owner's next tool needs the document's structure, not flattened text. scanscribe
`v0.3.0` already writes it (`export_document(result, "json")`, schema version 1), so the change is
in this server only: no scanscribe release or pin bump.

## What changes

- `start_ocr_job` accepts `format=json` on a Docling server.
- Docling JSON jobs keep one JSON object per page and the document's header.
- `get_ocr_result`, `output_path` and the stored `ocr-<id>.json` return wrapped documents.
- The server serves the schema as an MCP resource; `get_ocr_result` names it on JSON jobs.
- `jsonschema` becomes a declared dev dependency for the pin test.
- README, the tool descriptions, server instructions, ARCHITECTURE and the decision log describe
  the format.

### Non-goals

- HTML output (issue #16 keeps it out of scope).
- JSON from Paddle: it returns lines, with no blocks.
- A scanscribe release, pin bump, Docker or image change: a rebuild picks the change up.
- Serving scanscribe's own schema: it publishes none yet (D4).

## Terms

- **Docling server, Paddle server**: a server set to `SCANSCRIBE_MCP_ENGINE=docling` or `paddle`
  (ADR-0005: the engine is a server setting, one per environment).
- **`export_document`**: scanscribe's writer for a `DocumentResult` (a whole input: engine name,
  model revision, one `PageResult` per page, each holding `Block`s) in `text`, `markdown` or `json`.
- **Page object**: one entry of the JSON document's `pages` list: `number`, `truncated`,
  `decode_error` and `blocks`.
- **Header**: the document's `schema_version`, `engine` and `model_revision`.
- **Wrapped document**: `{schema_version, engine, model_revision, pages: [...]}` holding some or
  all page objects.
- **Block kind**: one of scanscribe's ten `BlockKind` values (`heading` … `picture`).
- **Inline limit**: `SCANSCRIBE_MCP_MAX_INLINE_CHARS`, the most characters a reply carries.
- **Cut to fit**: ending a reply at the last whole page under the inline limit and naming
  `next_first_page`, as the server already does for page ranges.
- **Schema resource**: the MCP resource `scanscribe://schemas/document-v1.json`.
- **Manual check**: a run on real hardware recorded in `docs/demos/<date>-<slug>/README.md`,
  on self-made pages, never book pages.

## Requirements

### R1 · A Docling server accepts json

`start_ocr_job` must accept `format=json` on a Docling server.
- **Given** a Docling server, **when** a job asks for `format=json`, **then** it is queued and the job reports `format: json`.

### R2 · A Paddle server refuses json

A Paddle server must refuse `format=json`, naming the engine, as it refuses `markdown`.
- **Given** a Paddle server, **when** a job asks for `format=json`, **then** `start_ocr_job` fails with a message naming Paddle.

### R3 · Pages come from scanscribe's writer

Each page object must come from `export_document` on a one-page `DocumentResult`, through `scanscribe.__all__` only.
- **Given** a fake engine's result, **when** a JSON job succeeds, **then** its whole result equals `export_document(result, "json")` byte for byte.

### R4 · A whole result is one document

A whole JSON result must be one wrapped document holding every page.
- **Given** a 3-page JSON job under the inline limit, **when** `get_ocr_result` runs with no range, **then** the reply parses as one document with pages 1 to 3 and validates against the schema.

### R5 · A page range is one document

A page range must be one wrapped document holding only the pages asked for.
- **Given** a 5-page JSON job, **when** pages 2 to 3 are asked for, **then** the reply is one valid document whose page numbers are 2 and 3.

### R6 · A reply cut to fit is one document

A JSON reply over the inline limit must be cut after its last whole page that fits, and still be one valid document.
- **Given** a whole result over the limit, **when** `get_ocr_result` runs with no range, **then** the reply is a valid document of pages 1 to k, `next_first_page` is k+1, and its text says to continue with `first_page=k+1`.
- **Given** a whole result whose page 1 alone is over the limit, **when** `get_ocr_result` runs with no range, **then** no document is returned inline, `next_first_page` is unset, and the text points to ranges, the URL or `output_path`, as for text.
- **Given** a range whose first page alone is over the limit, **when** it is asked for, **then** no document is returned inline, as for text.

### R7 · The stored result is a JSON file

Over HTTP a JSON job's result must be stored as `ocr-<id>.json` and served as `application/json`.
- **Given** a JSON job over HTTP, **when** its download URL is fetched, **then** the body equals the whole result and the content type is `application/json`.

### R8 · output_path writes the same document

Over stdio, `output_path` must write the whole wrapped document.
- **Given** a JSON job, **when** `output_path` is given, **then** the file equals the whole result.

### R9 · Every JSON reply carries the download URL

Over HTTP, `get_ocr_result` on a JSON job must return the download URL in every reply: whole, range or cut.
- **Given** a JSON job over HTTP, **when** any `get_ocr_result` call succeeds, **then** its structured content has `url`.

### R10 · The schema is an MCP resource

A Docling server must publish the schema resource.
- **Given** a Docling server, **when** a client reads `scanscribe://schemas/document-v1.json`, **then** it gets a JSON Schema.

### R11 · get_ocr_result names the schema

`get_ocr_result` on a JSON job must name the schema resource.
- **Given** a JSON job, **when** `get_ocr_result` succeeds, **then** its structured content has `schema: "scanscribe://schemas/document-v1.json"` and its text names it.

### R12 · The schema is pinned to scanscribe's real export

A test must validate `export_document`'s JSON of every block kind against the served schema.
- **Given** a `DocumentResult` using every `BlockKind`, with and without level, rows and bbox, and a truncated and an undecodable page, **when** it is exported and validated against the resource, **then** it passes.
- **Given** the schema, **when** the test runs, **then** its `kind` values equal `BlockKind`'s.

### R13 · Text, Markdown and Paddle results are unchanged

Text and Markdown results and every Paddle result must stay as they are.
- **Given** the existing tests, **when** they run, **then** they pass without edits to their expectations.

### R14 · The docs describe the format

README, the tool descriptions and the server instructions must describe `format=json` and where its schema lives.
- **Given** a Docling server, **when** a client finds `start_ocr_job` and `get_ocr_result` through `search_tools`, **then** their descriptions mention `json` and the schema resource.

## Decisions

### D1 · Each page is exported alone and kept as JSON

At job end the worker calls `export_document(DocumentResult(engine, model_revision, (page,)),
"json")` per page and keeps its single page object as a compact JSON string in `Job.blocks`, and
the header from the first export in a new `Job.header`. This extends the Docling plan's D2 (each
page kept as a rendered string, so ranges slice pages) to JSON; `jobs.py` stays free of scanscribe
types. Rejected: copying scanscribe's block writer (drifts; issue #16 forbids it); keeping the
`DocumentResult` (ties jobs to scanscribe); one whole export split after (the owner chose per page).

### D2 · One serializer wraps any set of pages

A wrapped document is the header plus the chosen page objects, written as scanscribe writes JSON
(`indent=1`, non-ASCII kept, final newline). So a whole result equals `export_document`'s output
(R3), and ranges, cut replies, `output_path` and the stored file share one code path. Rejected:
compact JSON inline (two formats of one result; the size saving doesn't remove the cut).
Details: notes.md#d2

### D3 · Inline up to the limit, cut at trailing pages, URL always

The owner's choice: unlike text, a whole JSON result over the inline limit is still returned
inline, cut after the last page that fits, with `next_first_page`. Ranges cut the same way.
On a cut whole reply `chars` stays the whole result's length and `first_page`/`last_page` name
the pages returned. Over HTTP every reply keeps the download URL it has today. The limit counts
the wrapped document's characters. Rejected: download link only (a second call before any structure); text's rule of
returning nothing when the whole is too long.

### D4 · The server carries its own strict schema

`src/scanscribe_mcp/schemas/document-v1.json` (JSON Schema 2020-12) is served on Docling servers
as `scanscribe://schemas/document-v1.json`, type `application/schema+json`. It is strict:
`schema_version` is `1`, `kind` is one of the ten kinds, and every object forbids unknown fields,
so any format change fails the pin test (D5). Rejected: generating it at run time (scanscribe
publishes none and `SCHEMA_VERSION` isn't public); serving it on Paddle servers (they never make
JSON).

### D5 · The pin test uses scanscribe's real writer

A test builds a `DocumentResult` from `typing.get_args(BlockKind)` covering every field's filled
and empty form, exports it with `export_document`, reads the schema through a real
`fastmcp.Client`, and validates with `jsonschema`. No engine is loaded. Rejected: validating
hand-written JSON (wouldn't catch a scanscribe change).

### D6 · The JSON text travels in the existing text field

`get_ocr_result` returns the wrapped document as its text block and in structured `text`, as for
text and Markdown, and adds `schema`. Rejected: a parsed object in structured content (the reply
twice; clients that read only structured content already get `text`).

## Assumptions

- Over stdio there is no document store, so "always the download URL" (D3) means over HTTP;
  stdio offers `output_path`.
- Python's `json` writes the same floats, rows and nulls when it reads and rewrites scanscribe's
  output, so the byte equality in R3 holds. The fake engine has no boxes or rows, so a test also
  runs the serializer over R12's every-kind result and compares it with `export_document`.
- `uv_build` packages the schema file inside `src/scanscribe_mcp/`; task 2.1 checks the wheel.
- fastmcp's `@mcp.resource` serves a static resource with a MIME type; checked against the
  installed source in task 2.1.

## Risks

- JSON with bounding boxes is several times longer than text per page → fewer pages per reply;
  D3 cuts and names `next_first_page`, and the URL gives the whole.
- A scanscribe bump changes the JSON → the pin test fails (D5); the schema moves to a new version.
- Re-serializing page objects drifts from scanscribe's whitespace → R3's equality test fails.

## Rollout & rollback

Ship with a rebuild of the Docling image; no setting or volume changes. Existing jobs are
unaffected. Rollback: redeploy the previous image; stored `.json` results stay downloadable until
their retention ends.

## Open questions

- None

## Impact

- Packages / directories: `src/scanscribe_mcp/` (`ocr_service.py`, `jobs.py`, `documents.py`,
  `server.py`, `service.py`, a new `schemas/`, the `start_ocr_job` and `get_ocr_result` tools),
  `tests/`, `pyproject.toml`, `uv.lock`, `README.md`, `docs/ARCHITECTURE.md`,
  `docs/decision-log.md`, `docs/demos/`
- Data: the document store gains `ocr-<id>.json` results
- Jobs / APIs: `start_ocr_job` (`format=json`), `get_ocr_result` (`schema` field, JSON replies),
  the new MCP resource

## Links

- Issue #16: this work and its acceptance criteria.
- `docs/plans/2026-12-09-docling-engine`: added Docling, `format` text/Markdown, and D2 (each page
  kept rendered so ranges slice pages); this plan extends D2 to JSON.
- ADR-0002 (HTTP security model: results download as attachments) and ADR-0005 (engine is a
  server setting).

## Phases

| Phase | Title | Status | Tasks |
| --- | --- | --- | --- |
| 01 | JSON results and their schema | in-progress | 0/11 |

## Decision log

- 2026-12-09 · D1 changed: the job's header field is `Job.json_header`, not `Job.header`, so its name says which format it belongs to (implementation review I5).
