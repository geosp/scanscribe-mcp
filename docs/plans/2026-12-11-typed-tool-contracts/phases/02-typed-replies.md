---
phase: 2
title: Typed replies and error codes
status: in-progress
branch: feat/18-typed-tool-contracts
base: 48e9e2af48965614f65eca4efccfae39d727527c
delivers: [R1, R2, R3, R5, R6, R8, R9]
design_review: { status: passed, rounds: 2, last: 2026-12-11 }
impl_review: { status: changes-requested, rounds: 1, last: 2026-12-11 }
approved: 2026-12-11
---

# Phase 02 · Typed replies and error codes

## Goal

All six tools advertise model-derived `outputSchema`s, their success payloads are
byte-compatible with today's and validate against them, branchable failures carry stable
codes, and protocol-level contract tests pin all of it in both discovery modes, on both
transports, with fake engines.

## Tasks

### 1. Reply models and builders

- [x] 1.1 Add `src/scanscribe_mcp/models.py` with the reply models from the audit
  (notes.md#audit): job replies shared by start/get/cancel, result-read and result-write
  replies, upload-link and upload-status replies; enums for `state`, `step`, `input`,
  `engine`; a field description everywhere (R1, D3). Verify: `mypy` clean;
  `model_json_schema()` of each model matches the audit's presence rules.
- [x] 1.2 Convert all reply construction to typed models: `results.py` helpers (`job_fields`,
  `reply`, `job_summary`, `flagged_pages` consumers) plus the three tools' inline structured
  dicts (`get_ocr_result` read and write, `check_upload`, `create_upload_link`), with
  builders setting exactly the keys the current code sets (`exclude_unset`) and prose
  derived from the same instance; align `get_ocr_job`'s `state` string comparison to the
  enum; capture today's fixture replies before the change and assert key-for-key parity
  after (R6). Verify: parity test green; existing tool tests pass with their assertions
  kept.

### 2. Declared contracts

- [x] 2.1 Declare `output_schema=<model>.model_json_schema()` on each of the six tools;
  pin the `input`-kind enumeration to the values in `ocr_service` and `uploads.py`
  (`folder`, `file`, `pdf`, `zip`, `images`) (R1, D2). Verify: eager `tools/list` and
  dynamic `search_tools` entries both carry the schema for all six; an `images`-upload
  reply validates.

### 3. Error envelope

- [x] 3.1 Give branchable service failures `ValueError` subclasses carrying stable codes
  (service stays MCP-free), and route all six tools' mapped exceptions and direct
  `ToolError` raises through one shared `results.py` mapper that *returns*
  `ToolResult(is_error=True)` with the envelope — raises cannot carry structured content,
  and no tool grows its own handler (notes.md#d4); keep `isError: true`, keep text,
  keep the no-paths rule (R5). Verify: each code's test asserts `error.code` and equal
  text semantics; grep shows error construction only in `results.py`.
- [x] 3.2 Keep unmapped failures text-only through `tool_errors`, and prove a raised
  `ToolError` and a returned error result reach the client identically in structure
  (flag + code-or-absence) in both modes (R5). Verify: parity test.

### 4. Protocol contract tests

- [x] 4.1 `tests/test_contract.py` matrix harness: fake engines × transports (in-process,
  stdio subprocess, HTTP process) × discovery modes, selected through harness config, not
  the environment (D5, R9). Verify: a lifecycle smoke case runs in every cell, and the
  whole existing suite passes in both modes with schemas live (the real strict-client
  guard).
- [x] 4.2 Discovery parity tests: exact-name search ranks first; the `search_tools` entry
  equals the eager `tools/list` entry including `outputSchema`; proxied result equals
  direct (`content`, `structuredContent`, `isError`, `_meta`) (R3). Verify: green on both
  transports.
- [x] 4.3 Schema validation tests: every edge fixture (empty page, flagged pages, JSON
  job cut at the limit, over-limit range, artifact reply, write reply, `files: []`,
  failed and expired jobs) validated against the advertised schema with `jsonschema`,
  both engines, both modes; plus the `get_ocr_result` read/write key-set rule (R2's third
  scenario). Verify: green; adding a stray field to one payload makes it fail (mutation
  check).
- [x] 4.4 Error and security parity: each D4 code equal on direct and proxied calls;
  unknown tool fails both paths; HTTP bearer rejection and hidden-tool rules unchanged in
  both discovery modes (R5, R8). Verify: green.
