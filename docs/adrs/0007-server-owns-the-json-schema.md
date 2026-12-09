---
status: accepted
date: 2026-12-09
supersedes: null
plan: docs/plans/2026-12-09-json-output
---

# ADR-0007: The server owns the JSON results' schema, pinned to scanscribe's writer

## Context

Docling jobs can return JSON: every block with its page, reading order, kind, text, heading level, table rows and bounding box. Tools downstream parse it, so they need a stable, published contract for it.

scanscribe owns the format: its `export_document(result, "json")` writes it, at schema version 1. But scanscribe publishes no JSON Schema, and its `SCHEMA_VERSION` constant isn't public. The server serves page ranges and results cut to fit a reply, so it rewraps scanscribe's page objects. That gives a second place where the format could drift.

Rejected alternatives:

- **Generating the schema at run time:** there is nothing public to generate it from.
- **Copying scanscribe's block writer into the server:** it would drift silently from scanscribe.
- **Serving no schema:** every client would have to reverse-engineer the format.

## Decision

We will carry a strict JSON Schema in the server and serve it on Docling servers as the MCP resource `scanscribe://schemas/document-v1.json`. Strict means every object forbids unknown fields, `kind` lists exactly scanscribe's `BlockKind` values, and `schema_version` is `1`. A test validates scanscribe's own export of every block kind against the schema as a client reads it, so any change to scanscribe's format fails the tests at the pin bump that brings it.

## Consequences

- Clients get one stable contract. `get_ocr_result` names the schema on every JSON reply.
- **Pin bumps:**
  - A scanscribe bump that changes the JSON fails the pin test.
  - The fix is a new schema version, `document-v2.json` beside v1, rather than an edit to v1, because clients may have cached v1.
  - New block kinds also need a new version: the enum is exact.
- **Writing JSON:** pages are exported through scanscribe's public `export_document`, one page at a time, and rewrapped with the same serializer settings. The server never writes the format's fields itself.
- **If scanscribe later publishes its own schema:** the server can serve that one at the same URI without clients noticing, provided the two agree.
- **Paddle servers:** they publish no schema, because they never write JSON.
