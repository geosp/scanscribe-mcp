---
phase: 1
title: JSON results and their schema
status: in-progress
branch: feat/16-json-output
base: a1f2bd2ce730b319c1e4f290426e0a9b607fe246
delivers: [R1, R2, R3, R4, R5, R6, R7, R8, R9, R10, R11, R12, R13, R14]
design_review: { status: passed, rounds: 1, last: 2026-12-09 }
impl_review: { status: changes-requested, rounds: 1, last: 2026-12-09 }
approved: 2026-12-09
---

# Phase 01 · JSON results and their schema

## Goal

A Docling job with `format=json` returns, stores and writes valid wrapped documents; the server
serves the schema that a test pins to scanscribe's real export; text, Markdown and Paddle results
are unchanged; a manual check on the GPU validates two real results against the served schema.

## Tasks

### 1. The schema

- [x] 1.1 Add `schemas/document-v1.json` and serve it as the schema resource on Docling servers only (D4, R10). Verify: a `fastmcp.Client` test reads it on Docling and finds no such resource on Paddle; the built wheel holds the file.
- [x] 1.2 Declare `jsonschema` as a dev dependency and relock with uv 0.13.5; add the pin test (D5, R12). Verify: the test passes, and fails when a kind is removed from the schema's enum.

### 2. Keeping and returning JSON

- [x] 2.1 Add `json` to the formats a Docling job accepts; Paddle's refusal covers it (R1, R2). Verify: tests for both servers in `tests/test_docling.py`.
- [x] 2.2 In the worker, export each page alone and keep its page object and the header on the job (D1). Verify: a fake-engine test that the whole result equals `export_document(result, "json")` (R3).
- [x] 2.3 Build whole results, ranges and cut replies as wrapped documents through one serializer (D2, D3). Verify: tests for R4, R5 and every R6 scenario, each reply parsed and validated against the schema; a test that the serializer over 1.2's every-kind result equals `export_document` (R3).
- [x] 2.4 Store JSON results as `ocr-<id>.json` with `application/json` in `MIME_TYPES`, and write them through `output_path` (R7, R8). Verify: an HTTP download test and a stdio `output_path` test.
- [x] 2.5 In `get_ocr_result`, add `schema` and name it in the text on JSON jobs; on a cut whole result report pages 1 to k and the `first_page=k+1` line; keep the download URL on every reply (D3, D6, R6, R9, R11). Verify: tests over HTTP of whole, range, cut and page-1-too-long replies, checking their text and structured content.

### 3. Docs and checks

- [x] 3.1 Describe `format=json` and the schema resource in the tool descriptions, server instructions, README, `docs/ARCHITECTURE.md` (including the attachments row) and a decision-log line for the new interface names; the ARCHITECTURE row notes that uploaded `.json` files now also download as `application/json` (R14). Verify: a test that the Docling tool descriptions name `json` and the resource.
- [x] 3.2 Run every AGENTS.md check from a clean checkout; existing text, Markdown and Paddle tests pass with no edits to their expectations (R13). Verify: the commands' output.

### 4. Manual check

- [x] 4.1 Rebuild the Docling image with `docker-compose.docling.yml`, run one whole JSON job and one page-range request on pages from `docs/demos/2026-12-09-docling-gpu-check/make_pages.py`, validate both against the schema read from the server, and record it in `docs/demos/<date>-docling-json/README.md`. No book material. Verify: the record shows both validations passing.
