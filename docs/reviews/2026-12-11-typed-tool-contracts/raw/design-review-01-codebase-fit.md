# Design Review · Codebase Fit — Discoverable, typed MCP tool contracts

Reviewer role: codebase fit (read-only). Scope: plan.md, phases 01–03, notes.md, all ADRs,
AGENTS.md/CLAUDE.md, checked against `main` in this repo. No repository file edited.

## Verdict

No Blockers. The plan is grounded: the six tools, the `results.py` helpers, the `JobState`/`Step`
enums, the served `scanscribe://schemas/document-v1.json` resource, the three test harnesses and
the fake engines it claims to reuse all exist and behave as described, and the FastMCP 4.2.4 source
backs the D2 mechanism. It misses four things that will cost rework (4 Major) and a handful of
inventory inaccuracies (5 Nit).

Installed state confirmed: `mcp-service-kit` **0.3.0**, `fastmcp` **4.2.4**, `scanscribe`
**v0.3.0** (`pyproject.toml:10,9,15`). Kit 0.3.0 already ships dynamic/eager discovery
(`.venv/.../mcp_service_kit/discovery.py:4`, default `dynamic`); it has `cache.py` but **no
`validation.py`/`OutputValidationMiddleware`** — the validator is new in 0.4.0.

---

## Major

### M1 · `get_ocr_result` has two success shapes but declares one `outputSchema`
- Where: plan.md R1/R2/D2 ("one canonical producer", "model-derived outputSchema"); notes.md#d3 and
  the audit's two rows `get_ocr_result (read)` / `get_ocr_result (write, stdio)`; phase 02 task 2.1
  ("on each of the six tools") and task 4.3 (fixture "write reply" must validate).
- Wrong: `get_ocr_result` is a single `@mcp.tool()` and must declare exactly one `output_schema`,
  yet it returns structurally different **success** payloads on the write branch vs the read
  branch. The read reply always sets `first_page`, `last_page`, `next_first_page`, `inline`, `text`;
  the write reply sets `output_path`/`chars` and omits all of those. One model cannot keep those
  read fields *required* (which D3 demands for "always-passed" fields, and which R1 wants the schema
  to "name") while also letting the write payload validate. Merging into one all-optional model
  contradicts D3 ("result-read and result-write replies" as distinct shapes) and weakens R1;
  declaring the read model makes write replies fall to the kit's `output_validation_failed`
  (plan.md Risks #1). The plan never says which model the tool declares or that the two must merge.
- Evidence: `src/scanscribe_mcp/features/get_ocr_result/tool.py:76-90` (write shape) vs `:98-118`
  (read shape); `results.py:114-124` (one `reply()` builds either). Phase 02 task 4.3 already plans to
  validate the write reply, so this is caught in CI rather than shipped — but the design is unspecified.

### M2 · Stable error codes from the central `tool_errors` mapping are unspecified, and parsing is ruled out
- Where: plan.md R5/D4; notes.md#d4; phase 02 tasks 3.1/3.2 ("return the structured error envelope at
  today's branchable raise sites", "map service exceptions to the D4 codes").
- Wrong: most branchable failures are raised deep inside `ocr_service` as **plain `ValueError`**
  carrying only a message, and `tool_errors` maps every `ValueError` to `ToolError(str(exc))` with no
  code — and it *raises*, it never returns structured content, so today's path cannot emit
  `structuredContent.error`. To give these distinct codes *without* parsing the message (D4 explicitly
  rejects parsing), the logic layer needs distinguishable exception types and the tool layer needs a
  way to return an error envelope. Only `QueueFullError`, `UnknownJobError`, `ServiceStuckError` exist
  as types today; `engine_option`, `invalid_arguments`, `needs_http`, `upload_link_busy` and the
  unknown-upload/document cases are indistinguishable plain `ValueError`. The plan does not say to add
  typed exceptions (the ADR-0004-compatible fix) or how `tool_errors`/raises become coded returns.
- Evidence: `ocr_service.py:442-449` (`lang`/`columns` → `engine_option`), `:368` ("pass exactly one
  input" → `invalid_arguments`), `:378` ("needs the HTTP server" → `needs_http`), `:521-523`
  ("upload(s) still arriving" → `upload_link_busy`), `:516`/`:545` (unknown upload/doc) — all plain
  `ValueError`; `results.py:20-35` (`tool_errors` raises text-only; re-raises `ToolError` unchanged).
  Codes today are only inferable from message text, which D4 forbids parsing.

### M3 · The R10 eager pre-check cannot run in eager mode as written — the harness strips the env var
- Where: plan.md R10 ("when it runs with `MCP_TOOL_DISCOVERY=eager`"); phase 01 task 2.1 ("run the
  whole suite with `MCP_TOOL_DISCOVERY=eager`"); notes.md#d5 ("R10 gate").
- Wrong: `tests/conftest.py` has an autouse `clean_env` fixture that deletes every `SCANSCRIBE_MCP_*`
  and `MCP_*` variable before each test, and no test sets discovery via config, so the kit's default
  **dynamic** mode always applies. Exporting `MCP_TOOL_DISCOVERY=eager` for a "whole suite" run is
  stripped before `AppConfig` is built, so the eager run silently runs dynamic again — a false green,
  and the eager pre-check (and the plan's rollout mitigation "R10 pre-check runs before schemas ship")
  is never actually exercised. It needs discovery injected via `AppConfig`/`BaseServerConfig` (or the
  kit's `--tool-discovery` flag), which the plan does not specify.
- Evidence: `tests/conftest.py:15-20` (deletes all `MCP_*`); `grep` finds no reference to
  `tool_discovery`/`eager` in any `tests/*.py`; `.venv/.../mcp_service_kit/discovery.py:4` and
  `config.py:116` (`tool_discovery` defaults to `dynamic`).

### M4 · Audit's `input`-kind inventory omits `images`, contradicting the Assumption that the inventory "matches production behavior"
- Where: plan.md Assumptions bullet 2 ("the audit's field inventory ... matches production behavior");
  notes.md#audit ("Input `kind` values ... `folder`, `file`, and the upload/plan kinds (pdf, zip)");
  phase 02 task 1.1/2.1 (reply models + "pin the final `input`-kind enumeration").
- Wrong: `input` is always present in `start_ocr_job`/`get_ocr_job`/`cancel_ocr_job` replies
  (`results.py:43`), and for page-image uploads through an `upload_id` (the common HTTP path) its value
  is `"images"`. The audit lists only folder/file/pdf/zip. A reply model whose `input` enum is built
  from the audit would mis-validate image-upload job replies, breaking R2 on the most-used HTTP input.
  Task 2.1's "pin the enumeration against the code" partly mitigates, but the Assumption that the
  inventory matches production is false as written, and the audit table is what task 1.1 builds from.
- Evidence: `uploads.py:367` `PDF, ZIP, IMAGES = "pdf", "zip", "images"`; `ocr_service.py:582`
  (`kind=plan.kind` for image uploads → `"images"`), reached from `_upload_input`/`plan_upload`.

---

## Nit

- **N1** — notes.md#audit `start_ocr_job` row says `page_images` is conditional "(input is a folder,
  count known)", but the code sets it whenever `page_count` is known, which also covers image/zip
  uploads (`start_ocr_job/tool.py:82`; `ocr_service.py:506,586`): the presence condition is understated.
- **N2** — notes.md#audit "Errors today" names only `check_upload`/`create_upload_link` as direct
  `ToolError` raisers, but `get_ocr_result` also raises `ToolError` directly
  (`get_ocr_result/tool.py:67`): the error inventory is incomplete (D4 covers the case via
  `invalid_arguments`, so only the prose is stale).
- **N3** — plan.md Risks says "replies carry the `engine` enum to branch on", but Paddle replies omit
  the `engine` key entirely (`results.py:45-49`); branching rests on its presence/absence and the
  model must keep `engine` optional.
- **N4** — notes.md#d2 cites `mcp_service_kit/validation.py` behavior, but the installed kit is 0.3.0
  and has no `validation.py` (grep confirms); that validator claim is checked against the v0.4.0 tag,
  not a runnable install, so AGENTS.md's "verify against installed source" cannot be satisfied until
  phase 01 bumps the pin — an evidence-provenance caveat, not a defect.
- **N5** — phase 03 task 2.1's verify step "every schema in the docs generated from the models, not
  hand-typed" is not enforced by the existing `tests/test_docs.py`, which only checks the README
  settings table and decision log (`test_docs.py:15-23`); it needs new generation/verification code the
  phases don't name.

---

## Checks, by review question

**1. Claims about the code.** Verified as described: all six tools exist and return
`fastmcp.tools.ToolResult` with no `output_schema` (`features/*/tool.py`), so `outputSchema=NONE`
is consistent with code. `results.py` provides `tool_errors`, `job_fields`, `flagged_pages`,
`flagged_lines`, `job_summary`, `reply` with the audit's `structured = {**fields, "message": first
block}` shape (`results.py:38-124`). `JobState`/`Step` are `StrEnum`s with exactly the audited values
(`jobs.py:22-42`). `SCHEMA_URI = "scanscribe://schemas/document-v1.json"` and the `mcp.resource`
serving it on Docling servers both exist (`ocr_service.py:88`, `service.py:172-186`). No invented
files/endpoints; every new path the plan creates (`models.py`, `docs/tool-contracts.md`,
`docs/demos/2026-12-11-typed-contract-client/`) is stated as new. Errors above (M4, N1, N2) are audit
inventory inaccuracies, not references to non-existent code.

**2. Reuse.** D5's harnesses all exist: in-process `fastmcp.Client` over `server.create_mcp_app()`
(`service_helpers.py:92-104`), the stdio subprocess launcher (`tests/stdio_launcher.py`) and the HTTP
process launcher (`tests/http_launcher.py`); fake paddle and docling engines exist (`fakes.py`), so
R9's engine-free CI is satisfiable with no new harness. Good fit: the repo never overrides
`create_mcp_app()`, so the 0.4.0 validator flows in automatically through the same call the tests use —
D1's "no API break" holds. `jsonschema` is already a dev dependency (`pyproject.toml:40`). No
reinvented wheel; the M3 finding is about the *missing* discovery-injection reuse, not about the
launchers.

**3. Project rules.** Applies: tests stay engine-free (satisfied via fakes); stdio stdout rule and
no-server-path-in-errors rule are honored (R5/R22, D4 "details never carry paths" — consistent with
`results.py:20-35` and `ocr_service.scrub`); HTTP security boundaries untouched (R8, ADR-0002);
"verify library/API behavior against installed source" is met for FastMCP 4.2.4 but *not* yet for the
0.4.0 validator (N4). The D1 migration "clear response caches" is a genuine no-op here: `src/` imports
no kit cache and registers no middleware (grep over `src/` is clean), so the guide's cache step is
correct. No schema/migration/backfill concern: the plan adds no stored state (plan.md Rollout:
"the document store, uploads and jobs are untouched"). No cross-package import or secret changes.

**4. ADRs.** In force and none contradicted (README table all `accepted`, no `supersedes`): 0001
(one worker/injected engine — the throwaway validator-proof server in phase 01 task 3.1 runs no OCR,
so the "all OCR through the worker" clause is not hit); 0002 (HTTP security — R8 keeps it); 0004
(layout — new `models.py` is MCP-free data and typed builders live in `results.py`, with error mapping
in the tool layer as the ADR prescribes; the M2 fix of adding typed domain exceptions in `ocr_service`
is compatible); 0005 (engine server setting — `engine` enum used); 0007 (server owns the document JSON
schema — R7/Non-goals correctly keep the served `document-v1.json` and the reply-model envelope
separate; the reply model treats `text` as an opaque string and only names the resource URI).

**5. Tasks.** Every requirement is delivered by a phase, in a building order (01 pin + prove the
validator + migration → 02 models/builders/declared schemas/error codes/contract matrix → 03 example +
docs + live demo): R10→01; R1,R2,R3,R5,R6,R8,R9→02; R4,R7→03. Scenarios are mostly testable as
written. Two scenario-level caveats: R10's Given names the `MCP_TOOL_DISCOVERY` env var the harness
strips (M3), and R1's "all six carry an `outputSchema` naming ... nullability" is in tension with
`get_ocr_result`'s dual shape (M1). R2's fixtures do include the write and artifact replies, so M1 is
surfaceable in CI. `tests/test_docs.py` will stay green under the README/decision-log edits (its table
rows and settings checks are unaffected), but the "generated schemas" verify step is not yet backed by
that test (N5).
