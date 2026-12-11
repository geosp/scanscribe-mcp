---
phase: 1
title: Adopt kit v0.4.0
status: draft
branch: null
base: null
delivers: [R10]
design_review: { status: changes-requested, rounds: 1, last: 2026-12-11 }
impl_review: { status: none, rounds: 0, last: null }
approved: null
---

# Phase 01 · Adopt kit v0.4.0

## Goal

The server runs on mcp-service-kit v0.4.0 with the kit's output validator active, every
existing test passes in eager and dynamic discovery, and the migration guide's steps are
worked through with their outcome recorded — before any tool gains a schema.

## Tasks

### 1. Pin and resolve

- [ ] 1.1 Pin `mcp-service-kit @ git+…@v0.4.0` and set `fastmcp>=4.2.4,<4.3` in
  `pyproject.toml`; refresh `uv.lock` with `uv sync --locked`-clean resolution (D1).
  Verify: `uv run python -c "import mcp_service_kit; print(mcp_service_kit.__version__)"`
  prints `0.4.0`; `uv lock --check` passes.

### 2. Migration-guide checks

- [ ] 2.1 Run the whole suite with discovery forced eager through the harness config
  (`BaseServerConfig(tool_discovery="eager")` in-process; `--tool-discovery eager` for the
  subprocess cells) and with the dynamic default (R10). Verify: both runs green; the eager
  run proves the untyped 0.3→0.4 upgrade behavior-neutral. Never force it via the
  environment — `tests/conftest.py` deletes `MCP_*` before each test (notes.md#d5).
- [ ] 2.2 Confirm no response cache is in use and record it in the phase notes for
  `docs/tool-contracts.md` (D1, migration step 2). Verify: grep over `src/` shows no
  `mcp_service_kit.cache` import and no middleware registration; note added.

### 3. Validator behavior visible

- [ ] 3.1 Prove the kit validator is active in this server: a throwaway kit-built server
  with one deliberately broken typed tool yields `isError: true` with
  `error.code == "output_validation_failed"` and the original payload in
  `error.details`, in both discovery modes (D5). Verify: new test passes on stdio and
  in-memory.
