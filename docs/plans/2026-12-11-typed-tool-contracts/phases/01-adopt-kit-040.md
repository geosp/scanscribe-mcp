---
phase: 1
title: Adopt kit v0.4.0
status: in-progress
branch: feat/18-typed-tool-contracts
base: 14529a1159f9910c58a55a6d9213190ef1930df7
delivers: [R10]
design_review: { status: passed, rounds: 2, last: 2026-12-11 }
impl_review: { status: changes-requested, rounds: 2, last: 2026-12-11 }
approved: 2026-12-11
---

# Phase 01 · Adopt kit v0.4.0

## Goal

The server runs on mcp-service-kit v0.4.0 with the kit's output validator active, every
existing test passes in eager and dynamic discovery, and the migration guide's steps are
worked through with their outcome recorded — before any tool gains a schema.

## Tasks

### 1. Pin and resolve

- [x] 1.1 Pin `mcp-service-kit @ git+…@v0.4.0` and set `fastmcp>=4.2.4,<4.3` in
  `pyproject.toml`; refresh `uv.lock` with `uv sync --locked`-clean resolution (D1).
  Verify: `uv run python -c "import mcp_service_kit; print(mcp_service_kit.__version__)"`
  prints `0.4.0`; `uv lock --check` passes.

### 2. Migration-guide checks

- [x] 2.1 Add a discovery-mode switch the tests can use: `tool_discovery` parameters on
  the in-process harnesses (`service_helpers`, `http_helpers` build `BaseServerConfig`),
  and a `--tool-discovery` flag parsed by `tests/stdio_launcher.py` and
  `tests/http_launcher.py` (they call `run()` directly, so the production CLI's flag
  never reaches them). Verify: one smoke test starts each harness in eager and in
  dynamic and sees the catalog difference.
- [x] 2.2 Run the whole suite eager and dynamic through that switch (R10). Verify: both
  runs green — the eager run proves the untyped 0.3→0.4 upgrade behavior-neutral. Never
  force it through the environment: `tests/conftest.py` deletes `MCP_*` in the pytest
  process and the launchers ignore unknown CLI flags (notes.md#d5).
- [x] 2.3 Confirm no response cache is in use and record it in the phase notes for
  `docs/tool-contracts.md` (D1, migration step 2). Verify: grep over `src/` shows no
  `mcp_service_kit.cache` import and no middleware registration; note added.

### 3. Validator behavior visible

- [x] 3.1 Prove the kit validator is active in this server: a throwaway kit-built server
  with one deliberately broken typed tool yields `isError: true` with
  `error.code == "output_validation_failed"`, in both discovery modes, and record the
  exact `error.details` key holding the original payload (D5). Verify: new test passes on
  stdio and in-memory; the recorded key feeds R4's reconciliation wording and
  `docs/tool-contracts.md`.
