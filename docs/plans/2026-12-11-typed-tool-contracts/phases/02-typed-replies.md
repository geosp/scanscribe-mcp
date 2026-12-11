---
phase: 2
title: Typed replies and error codes
status: draft
branch: null
base: null
delivers: [R1, R2, R3, R5, R6, R8, R9]
design_review: { status: none, rounds: 0, last: null }
impl_review: { status: none, rounds: 0, last: null }
approved: null
---

# Phase 02 · Typed replies and error codes

## Goal

All six tools advertise model-derived `outputSchema`s, their success payloads are
byte-compatible with today's and validate against them, branchable failures carry stable
codes, and protocol-level contract tests pin all of it in both discovery modes, on both
transports, with fake engines.

## Tasks

### 1. Reply models and builders

- [ ] 1.1 Add `src/scanscribe_mcp/models.py` with the reply models from the audit
  (notes.md#audit): job replies shared by start/get/cancel, result-read and result-write
  replies, upload-link and upload-status replies; enums for `state`, `step`, `input`,
  `engine`; a field description everywhere (R1, D3). Verify: `mypy` clean;
  `model_json_schema()` of each model matches the audit's presence rules.
- [ ] 1.2 Convert `results.py` builders (`job_fields`, `reply`, `job_summary`,
  `flagged_pages` consumers) to typed construction with `exclude_unset` dumps, keeping
  text derivation from the same instance; capture today's fixture replies before the
  change and assert key-for-key parity after (R6). Verify: parity test green; existing
  tool tests pass with their assertions kept.

### 2. Declared contracts

- [ ] 2.1 Declare `output_schema=<model>.model_json_schema()` on each of the six tools;
  pin the final `input`-kind enumeration from the code (R1, D2). Verify: eager
  `tools/list` and dynamic `search_tools` entries both carry the schema for all six.

### 3. Error envelope

- [ ] 3.1 Return the structured error envelope at today's branchable raise sites and map
  service exceptions to the D4 codes (notes.md#d4); keep `isError: true`, keep text, keep
  the no-paths rule (R5). Verify: each code's happy-path-of-the-error test asserts
  `error.code` and equal text semantics.
- [ ] 3.2 Keep unmapped failures text-only through `tool_errors`, and prove a raised
  `ToolError` and a returned error result reach the client identically in structure
  (flag + code-or-absence) in both modes (R5). Verify: parity test.

### 4. Protocol contract tests

- [ ] 4.1 `tests/test_contract.py` matrix harness: fake engines × transports (in-process,
  stdio subprocess, HTTP process) × discovery modes (D5, R9). Verify: a lifecycle smoke
  case runs in every cell.
- [ ] 4.2 Discovery parity tests: exact-name search ranks first; the `search_tools` entry
  equals the eager `tools/list` entry including `outputSchema`; proxied result equals
  direct (`content`, `structuredContent`, `isError`, `_meta`) (R3). Verify: green on both
  transports.
- [ ] 4.3 Schema validation tests: every edge fixture (empty page, flagged pages, JSON
  job cut at the limit, over-limit range, artifact reply, write reply, `files: []`,
  failed and expired jobs) validated against the advertised schema with `jsonschema`,
  both engines, both modes (R2). Verify: green; adding a stray field to one payload makes
  it fail (mutation check).
- [ ] 4.4 Error and security parity: each D4 code equal on direct and proxied calls;
  unknown tool fails both paths; HTTP bearer rejection and hidden-tool rules unchanged in
  both discovery modes (R5, R8). Verify: green.
