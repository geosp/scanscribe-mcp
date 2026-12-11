---
phase: 3
title: Programmatic example, docs, live check
status: in-progress
branch: feat/18-typed-tool-contracts
base: 61ccaed32dcb901f18e58a6671668b3c47060ed4
delivers: [R4, R7]
design_review: { status: passed, rounds: 2, last: 2026-12-11 }
impl_review: { status: changes-requested, rounds: 3, last: 2026-12-11 }
approved: 2026-12-11
---

# Phase 03 · Programmatic example, docs, live check

## Goal

A deterministic client demonstrates the full lifecycle with no LLM and no prose parsing,
`docs/tool-contracts.md` documents every contract, error and artifact path, and the live
engine check is recorded.

## Tasks

### 1. Example client

- [x] 1.1 Add `docs/demos/2026-12-11-typed-contract-client/check_client.py`, mirroring
  the in-house `docs/demos/*/check_client.py` pattern and generated-input style: the kit
  recipe (mode detection, exact-name search, schema fetch, direct/proxied call,
  `jsonschema` validation of non-error results only, branch on `isError` + `error.code`)
  driving a whole OCR job, including reconciliation of an `output_validation_failed` from
  the failure's `error.details` payload with no blind retry (R4, D5); runs against a live
  URL or stdio command, `--mode`/`--transport` flags. Verify: passes against the
  in-process fake and the stdio subprocess fixture in CI.

### 2. Docs

- [x] 2.1 Write `docs/tool-contracts.md` per D6: reply tables and payloads per tool, the
  D4 code table with the no-blind-retry rule and the error-result `structuredContent`
  interop caveat, the document-JSON vs envelope section with the inline-text and artifact
  consumption paths (R7), and migration notes for 0.3→0.4 plus rollback. Verify:
  `tests/test_docs.py` green, extended to regenerate the tables from
  `model_json_schema()` and fail on drift; nothing hand-typed.
- [x] 2.2 Point README and `docs/ARCHITECTURE.md` at the contracts page; record the
  adopted decisions in `docs/decision-log.md` (kit pin, explicit-schema mechanism, error
  codes), each marked with the release that ships it so a rollback can annotate it.
  Verify: links resolve; docs test green.

### 3. Live verification

- [ ] 3.1 Run `check_client.py` end to end on the owner's GPU machine using only
  generated/synthetic page inputs (no book text per AGENTS.md, nothing OCR'd into the
  record): Paddle stdio and Docling HTTP with a `format=json` job, validating every
  reply against the advertised schemas and fetching the document artifact; record the run
  in `docs/demos/2026-12-11-typed-contract-client/README.md` (demo format, R9). Verify:
  the owner or their delegate signs the record.
