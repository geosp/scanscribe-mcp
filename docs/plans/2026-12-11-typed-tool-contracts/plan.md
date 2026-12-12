---
title: Discoverable, typed MCP tool contracts
status: closed
created: 2026-12-11
updated: 2026-12-12
risk: rigorous
triggers: [public-contract, migration]
design_review: { status: passed, rounds: 2, last: 2026-12-11 }
approved: 2026-12-11
adr_review: 2026-12-12
---

# Discoverable, typed MCP tool contracts

## Summary

All six tools return native `structuredContent`, but none advertises an `outputSchema`
(verified live), so a program can only consume them from prose knowledge. This plan pins
mcp-service-kit v0.4.0, caps FastMCP to the kit's audited window, gives every tool a
Pydantic-model-derived `outputSchema`, and keeps success replies key-for-key identical —
the change is still additive-BREAKING, because strict clients begin validating the new
schemas. Each tool keeps returning its `ToolResult` — text blocks included — with the
reply model as the single canonical producer, declared through an explicit
`output_schema=`. Branchable failures gain an `{"error": {code, message, details?}}`
envelope inside the `isError: true` result. Contract tests cover both discovery modes,
both transports and both engine fakes; a standalone client shows LLM-free consumption.

```mermaid
flowchart LR
  M[Reply models] -->|dump exclude_unset| R[ToolResult success payload] --> V[Kit validator, successes only]
  M -->|model_json_schema| S[output_schema=] --> V
  E[Error results: isError + code] --> C[Client]
  V --> C
```

## Why

`mx-knowledge` will consume this server through a thin adapter (issue #18, downstream
geosp/mx-knowledge#9). Every tool today returns `ToolResult`, so FastMCP derives no
`outputSchema` (all six verified under eager `tools/list`), the kit validates nothing, and
a client must hardcode each reply's shape. The kit release closing the upstream
prerequisite shipped as v0.4.0, so adoption is unblocked.

## What changes

- Pin `mcp-service-kit@v0.4.0`, cap `fastmcp` inside the kit's window, refresh `uv.lock`.
- New `models.py`: one reply model per tool reply shape; reply construction moves from
  today's inline dicts (three tools build them in `tool.py`) onto typed models, and one
  typed `results.py` helper stays the single place that serializes them (D3).
- Each `@mcp.tool()` declares `output_schema=` from its model (R1, R2).
- Branchable failures return a structured error envelope with a stable code inside the
  normal `isError: true` result (R5).
- Protocol contract tests: discovery parity, schema validation of every fixture, error
  parity, both modes, both transports (R3, R4, R9).
- New `docs/tool-contracts.md` (field semantics, payloads, error codes, migration),
  linked from README and ARCHITECTURE (R7, R10).
- **BREAKING** (additive, per migration notes): tools advertise an `outputSchema` and
  error results may carry `structuredContent.error`; `isError` and text content stay as
  today.

### Non-goals

- Knowledge ingestion, indexing or lifecycle: geosp/mx-knowledge#9 owns those.
- Engine behavior: OCR and document processing stay in the scanscribe library.
- The Docling document JSON schema and its served resource: unchanged (ADR-0007).
- A parallel envelope, retry wrapper or cache: the kit's mechanisms are used as-is (ADR-0004 layout stays).

## Terms

- **the kit**: `mcp-service-kit`, the library this server is built on; it adds discovery modes and server-side output validation on top of FastMCP, the MCP library that derives schemas and serializes tool results.
- **`structuredContent`**: the structured JSON part of an MCP result, separate from the human-readable text blocks.
- **`ToolResult`**: the FastMCP type handlers return, carrying text blocks, `structuredContent` and `isError`; a handler annotated `-> ToolResult` derives no `outputSchema` on its own — hence the explicit declarations here.
- **service tool**: one of the six OCR/upload tools this server registers, as distinct from the kit's reserved `search_tools`, `call_tool` and `get_instructions`.
- **engine**: this server's OCR backend, **Paddle** or **Docling**; "engine fakes" are the test stand-ins in `tests/fakes.py` (CI needs no GPU, Paddle or PyTorch).
- **fixture**: a recorded reply captured from a fake-engine call, reused to validate the schema (R2) and to prove wire parity (R6).
- **typed tool**: advertises an `outputSchema`; the kit validates its plain successful results. Today all six are **legacy tools** (no schema).
- **eager / dynamic discovery**: `tools/list` shows the whole catalog versus the catalog hidden behind the reserved tools (kit default: dynamic).
- **direct / proxied call**: `tools/call` naming the tool versus naming `call_tool`.
- **reply model**: the Pydantic class that is the single source of one tool reply's structured fields and their schema.
- **summary lines / `message`**: the human prose a reply builds from its data fields, sent as the first text block and mirrored into `structuredContent.message` so clients shown only structured content still see it (R6 keeps this unchanged).
- **error envelope**: `{"error": {"code", "message", "details"?}}` inside an error result's `structuredContent`, per the kit's CONTRACT.md.
- **pagination**: a reply over the server's `max_inline_chars` inline limit omits `text` (`inline: false`) or cuts at a page boundary and reports `next_first_page`.
- **flagged pages**: a Docling job's `truncated_pages` / `unreadable_pages` lists.
- **document artifact**: the whole-text file an HTTP job reply links by `document` id and `url`.

## Requirements

### R1 · Every tool is typed

Every service tool this server registers must advertise an object `outputSchema` derived
from a domain reply model; a generic unconstrained object is never the only contract.
- **Given** a server on either engine, **when** a client lists or searches tools, **then** all six service tools carry an `outputSchema` naming their fields, types and nullability.

### R2 · Success results validate

Every plain successful reply must validate against its tool's advertised `outputSchema`, on both engines and at every fixture edge case.
- **Given** a succeeded job with an empty or unreadable page, **when** the client checks the reply against the advertised schema, **then** it validates.
- **Given** a JSON job cut at the inline limit, **when** its paged reply is checked, **then** it validates, including `next_first_page` and `schema`.
- **Given** a `get_ocr_result` read or write reply, **when** its key set is checked against the rule for that branch, **then** it holds exactly the keys that branch sets (the merged model alone cannot catch a wrong-shape reply).

### R3 · Discovery parity between modes

A dynamic `search_tools` entry must equal the eager `tools/list` entry, `outputSchema` included, and a proxied call must equal a direct call.
- **Given** the same server in both modes, **when** a client takes a tool's entry and calls it both ways, **then** the entries and result fields are equal.

### R4 · Deterministic consumption without an LLM

A program must be able to find a tool by exact name, take its schemas, call it in either
mode, validate the native `structuredContent`, and branch on failures — never by parsing
text.
- **Given** the example client, **when** it drives a job on either transport in either mode, **then** every reply validates and failures surface from `isError` and the code.
- **Given** an `output_validation_failed` on `start_ocr_job`, **when** the client reconciles it, **then** it takes the already-created job id from the failure's `error.details` payload (exact key fixed by phase-01 task 3.1) and never blindly retries.

### R5 · Failures stay errors and become branchable

A failure must never arrive as a successful structured result, and branchable failures must return the error envelope with a stable code.
- **Given** an unknown job id, **when** `get_ocr_job` runs, **then** the result is `isError: true` with `error.code == "unknown_job"` and no server path in it.
- **Given** any mapped tool failure, **when** the call goes through `call_tool`, **then** the proxied result carries the same flag and code as the direct one.

### R6 · The success wire does not change

Field names, semantics, key presence, text blocks and the `message` mirror must stay as
today: the typed builder sets exactly the keys the current code sets (`exclude_unset`),
and prose comes from the same instance.
- **Given** fixture replies recorded before the change, **when** they run after it, **then** content blocks and structured keys are identical ignoring order.

### R7 · Document JSON stays separate

The Docling document JSON stays governed by the served `document-v1.json` resource (ADR-0007), and the docs must give the deterministic consumption path for inline text and for the artifact.
- **Given** a succeeded `format=json` job, **when** its reply is consumed, **then** `schema` names the resource and the inline text or artifact URL parse without display-text interpretation.

### R8 · Security boundaries untouched

Bearer-token HTTP authorization, hidden-tool rules, upload-link rules, stdio trust and the size and page limits must behave exactly as today.
- **Given** an unauthorized HTTP request, **when** it discovers or calls, **then** the existing rejection is unchanged, in both discovery modes.

### R9 · CI stays engine-free; live checks are recorded

Contract tests run on fake engines with no GPU, Paddle or PyTorch, and the live-engine check is a recorded demo.
- **Given** a clean CPU checkout, **when** CI runs, **then** every contract test passes on fakes.

### R10 · Kit adoption follows the migration guide

The pinned kit and FastMCP versions get recorded, and the kit's 0.4 migration steps are
worked through with their outcome recorded.
- **Given** the suite on kit v0.4.0 before schemas land, **when** it runs in eager mode through the new test harness switch (phase 01 task 2.1, since the environment gets deleted and the launchers see no CLI flag), **then** no result is rejected — the guide's pre-check, here proving the untyped upgrade behavior-neutral.

## Decisions

### D1 · Pin kit v0.4.0, cap FastMCP to the kit's window

Pin the kit tag and set `fastmcp>=4.2.4,<4.3`, the window the kit audited (its search and
validator rely on FastMCP internals). Verified: the kit diff 0.3→0.4 only adds the
validator middleware, and this repo uses no kit cache, so the guide's cache flush is a
documented no-op. Rejected: waiting for kit 1.0; copying the validator into this repo.
Details: notes.md#d1

### D2 · Explicit `output_schema=` with `ToolResult` handlers

Each tool keeps its crafted text blocks (including `get_ocr_result`'s raw-text block) by
returning `ToolResult` and declaring `output_schema=<model>.model_json_schema()`; the kit
validates success payloads and passes error results through. Rejected: returning the
model directly (FastMCP then generates content from the dump — prose and the raw-text
block are lost and nulls always appear); `model | ToolResult` unions (a
`ToolResult`-declared tool gets no schema at all). Details: notes.md#d2

### D3 · One shared reply-model module, `exclude_unset` dumps

`models.py` holds all reply models; builders pass exactly the fields the current branch
sets and dump `mode="json", exclude_unset=True`, so key presence matches today exactly
while the same class yields the schema. `get_ocr_result`'s read and write replies share
one model whose branch-specific fields are all optional, descriptions naming the branch;
builders derive the summary from the data fields, then set `message` on the same instance.
`engine` stays optional: Paddle replies omit it. Rejected: models per feature folder (the
job reply is shared by three tools and lives in `results.py` today); emitting absent
fields as nulls (changes the wire for no consumer's benefit). Details: notes.md#d3

### D4 · Stable error codes as a versioned list, via typed exceptions

Branchable service failures gain `ValueError` subclasses carrying a stable code (the
service stays MCP-free per ADR-0004). One shared mapper in `results.py` (a sibling of
`tool_errors`, reused by all six tools — no per-tool `try/except`) turns a mapped
exception into a *returned* `ToolResult(is_error=True)` with the envelope (a raise
carries no structured content); unmapped failures keep today's text-only raise.
notes.md#d4 enumerates the coded set — every synchronous, caller-facing `ValueError`;
codes are added, never removed, and none is parsed from text. Engine and worker failures
are not codes: they end the job (`state: failed`, error text on a successful reply),
where clients branch. Rejected: a code inside the success schema (failures would read as
successes); per-tool handlers (diverges from D3's single producer). Details: notes.md#d4

### D5 · Contract tests reuse the existing harnesses

In-process `fastmcp.Client`, the raw-JSON-RPC stdio session and the HTTP process launcher,
parameterized over eager and dynamic discovery through harness config, never the
environment; `jsonschema` validates fixtures against the advertised schemas; the example
follows the kit's tested `contract_client.py` recipe. Rejected: HTTP-only or
in-process-only coverage (the issue names both transports and both modes).
Details: notes.md#d5

### D6 · One contracts page, linked from README and ARCHITECTURE

`docs/tool-contracts.md` carries payload tables, the code list, document-JSON
consumption and migration, with tables generated from the models and guarded by a
`test_docs.py` extension; the existing pages stay a quickstart and an architecture
overview. Rejected: growing README by several hundred lines (buried quickstart, paid on
every session per the token-budget rules). Details: notes.md#d6

## Assumptions

- `mx-knowledge` has no adapter merged (verified: none in its `main` tree), so every wire change here is additive for real consumers.
- The audit's field inventory (notes.md#audit) matches production behavior; R2's fixtures
  are the check.
- The owner will run or delegate the GPU manual check as for the 2026-12-09 demos.
- No kit response cache is in use here (verified in `src/`), so the upgrade has no stale
  cache to flush.

## Risks

- A reply model drifts from what a tool sends → the kit turns that success into
  `output_validation_failed`. Mitigation: one canonical producer (D3) and every fixture
  validated in CI on both engines and modes.
- `start_ocr_job` retried after a validation failure could duplicate a job (the tool
  already ran) → R4 makes reconciliation from `error.details.structured_content` part of
  the required client path, demonstrated by the example client.
- A strict eager-mode client rejects a shape during rollout → the full suite and the
  contract matrix must pass in eager *with* schemas (phase-02 gate); the phase-01
  pre-check only proves the untyped upgrade behavior-neutral.
- FastMCP 4.3 breaks the kit's internal hooks → the cap keeps resolution inside the
  audited window; the kit's weekly CI gates any rise.
- Engine-conditional fields make the shared model loose → descriptions name each group's engine and replies carry `engine` to branch on; a later minor may split models.
- The merged all-optional `get_ocr_result` model cannot forbid a wrong-branch key set → contract tests assert each reply's key set against its branch rule (R2 scenario 3).

## Rollout & rollback

Kit pin and pre-check (01) → typed replies and codes (02) → example, docs, live demo
(03) → owner merges and tags the release mx-knowledge#9 pins. No stored-state migration:
the document store, uploads and jobs are untouched. Rollback: re-pin kit v0.3.0 (the
`fastmcp` cap can stay — 0.3.0 accepts the same window), revert the schema commits, and
annotate the decision-log entries; clients must tolerate a missing `outputSchema` and
missing `error.code` (documented).

## Open questions

- None.

## Impact

- Packages / directories: `src/scanscribe_mcp` (new `models.py`; `results.py`;
  `features/*/tool.py`; `pyproject.toml`, `uv.lock`), `tests/`, `docs/`,
  `docs/decision-log.md`.
- Data: none.
- Jobs / APIs: the six tools' advertised metadata and error results; the served
  document schema resource unchanged.

## Links

- Issue #18 — audit and enforce typed output schemas; its kit prerequisite shipped as v0.4.0.
- Kit `docs/CONTRACT.md` — the tool contract, client recipe, error shape and migration
  followed here.
- geosp/mx-knowledge#9 — downstream pin-and-validate; out of scope here.
- ADR-0004 — pandoc-mcp layout on the kit, which D2 keeps.
- ADR-0007 — this server owns the document JSON schema, which R7 keeps separate.

## Phases

| Phase | Title | Status | Tasks |
| --- | --- | --- | --- |
| 01 | Adopt kit v0.4.0 | done | 5/5 |
| 02 | Typed replies and error codes | in-progress | 9/9 |
| 03 | Programmatic example, docs, live check | approved | 0/4 |

## Decision log

<!-- One dated line per change made after approval. -->
