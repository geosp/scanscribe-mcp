---
phase: 3
title: Programmatic example, docs, live check
status: draft
branch: null
base: null
delivers: [R4, R7]
design_review: { status: none, rounds: 0, last: null }
impl_review: { status: none, rounds: 0, last: null }
approved: null
---

# Phase 03 · Programmatic example, docs, live check

## Goal

A deterministic client demonstrates the full lifecycle with no LLM and no prose parsing,
`docs/tool-contracts.md` documents every contract, error and artifact path, and the live
engine check is recorded.

## Tasks

### 1. Example client

- [ ] 1.1 Add `docs/demos/2026-12-11-typed-contract-client/check_client.py`: the kit
  recipe (mode detection, exact-name search, schema fetch, direct/proxied call,
  `jsonschema` validation, branch on `isError` + `error.code`) driving a whole OCR job;
  runs against a live URL or stdio command, `--mode`/`--transport` flags (R4, D5).
  Verify: passes against the in-process fake and the stdio subprocess fixture in CI.

### 2. Docs

- [ ] 2.1 Write `docs/tool-contracts.md` per D6: reply tables and payloads per tool, the
  D4 code table with the no-blind-retry rule for `output_validation_failed`, the
  document-JSON vs envelope section with the inline-text and artifact consumption paths
  (R7), and migration notes for 0.3→0.4 plus rollback. Verify: `tests/test_docs.py`
  green; every schema in the docs generated from the models, not hand-typed.
- [ ] 2.2 Point README and `docs/ARCHITECTURE.md` at the contracts page; record the
  adopted decisions in `docs/decision-log.md` (kit pin, explicit-schema mechanism, error
  codes). Verify: links resolve; docs test green.

### 3. Live verification

- [ ] 3.1 Run `check_client.py` end to end on the owner's GPU machine: Paddle stdio and
  Docling HTTP with a `format=json` job, validating every reply against the advertised
  schemas and fetching the document artifact; record the run in
  `docs/demos/2026-12-11-typed-contract-client/README.md` (demo format, R9). Verify: the
  owner or their delegate signs the record.
