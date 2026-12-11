# Design review · Discoverable, typed MCP tool contracts

Reviewer lens: zoom-out (root cause, simplicity, placement, failure modes, rollout).
Inputs read: `plan.md`, all three `phases/*.md`, `notes.md`, `docs/adrs/*`, and the live code
(`results.py`, `server.py`, `service.py`, `ocr_service.py`, `jobs.py`, `uploads.py`, all six
`features/*/tool.py`, `pyproject.toml`), plus the installed `fastmcp 4.2.4` result path and the
published kit `v0.4.0` `validation.py` (the tag exists; the repo still runs `v0.3.0`).

Bottom line: the plan addresses the real root cause and is internally coherent; its contract
tests cover most drift. The weak side is the **error-envelope deliverable (R5/D4)**: the plan
names a mechanism ("mapping stays in `results.tool_errors`") that cannot produce distinct codes
from today's code, lists at least one code that is unreachable as a tool error, and makes a
contract promise (`isError`+`code` consumption, R4) that undercuts the plan's own
duplicate-job mitigation. I found no Blockers.

---

## 1. Root cause

The stated problem is that the six tools return `ToolResult`, so FastMCP derives no
`outputSchema`, "the kit validates nothing, and a client must hardcode each reply's shape"
(plan.md Why, notes.md audit l.6-9). Verified: no tool passes `output_schema=` and every handler
is annotated `-> ToolResult` (e.g. `features/start_ocr_job/tool.py:34,70`), so no schema is
derived — the audit's `outputSchema=NONE` claim matches the code.

The plan attacks this directly: one reply model per shape is both the schema source
(`model_json_schema()`) and the structured-content producer (`results.py`), declared through an
explicit `output_schema=` (R1, R2, D3). That is a cause fix, not a symptom patch: schema and
payload come from one class, so they cannot independently drift, and the kit validator then
enforces it on the server in both modes (confirmed in kit `validation.py`: success of any tool
with `output_schema` set is validated, error results / reserved tools pass through).

One residual is a design tension, not a regression: keeping `ToolResult` (to preserve crafted
text blocks and per-call key omission, D2) is what forces the explicit-schema plumbing. The plan
justifies it (R6 byte-parity) and the alternative is rejected with correct reasoning (`notes.md`
D2, matching `fastmcp/tools/base.py` `_serialize_to_jsonable`/`_convert_to_content`). No finding.

## 2. Simplicity

- No clearly smaller change reaches the same stated result. Dropping the error envelope, the
  two-transport/two-mode matrix, or the docs page would each violate a named requirement (R5,
  R3/R8, R7/R10 respectively); the issue explicitly names both transports and both modes.
- The whole `models.py` + `exclude_unset` mechanism exists only to satisfy R6 (success wire
  identical, raw-text block kept, nulls not forced in). That is a stated need, not a speculative
  one. The complexity is proportional to a stated requirement, so this is not over-build.

Nit — The model-vs-text-block machinery (below, Finding C) is where the plan is simplest to
mis-execute; a smaller first cut could declare schemas on the three simple tools
(`create_upload_link`, `check_upload`, `cancel_ocr_job`) before tackling the shared job model and
`get_ocr_result`, to surface the kit/parity surprises earlier. (phases/02, whole phase ordering.)

## 3. Placement

- `models.py` at the package top level next to `results.py`/`service.py`, error mapping kept in
  `results.tool_errors`, tools stay thin — this matches ADR-0004 and where similar logic already
  lives. Good.

**Major — Finding D · "results.py stays the only producer of structured content" (R6) is
contradicted by where structured content is built today.** plan.md What-changes ("`results.py`
reply helpers … stay the only producer of structured content (R6)") and notes.md audit l.5-7
assert `results.reply()` is the producer, but three tools hand-build their structured dicts
inside `tool.py`, not in `results.py`: `features/get_ocr_result/tool.py:76-90` (write reply) and
`:98-120` (read reply), `features/check_upload/tool.py:78-88`,
`features/create_upload_link/tool.py:59-67`. Phase-02 task 1.2 lists only the job-side helpers
(`job_fields`, `reply`, `job_summary`, "flagged_pages consumers"); it never says these three
inline builders move into typed builders. Either R6's "only producer" claim is aspirational (and
those replies then lack a single typed producer, weakening R1/R2 for them) or the relocation is
missing from the tasks. Evidence: the four `tool.py` sites above vs plan.md R6 / notes.md l.5-7.

## 4. Failure modes

Production data volumes / run-twice / timeout of the OCR machinery are unchanged by this plan;
the new machinery (models, kit validator) is small and per-reply, and the kit compiles cached
validators off-thread (kit `validation.py` `anyio.to_thread` + `lru_cache`). Those are fine. The
problems are in the error path the plan introduces.

**Major — Finding A · The error-code mapping mechanism is unspecified and, as stated, cannot
work.** D4/plan.md says mapping "stays in `results.tool_errors` + explicit returns at today's
raise sites," and D4 explicitly rejects "parsing today's text." But `tool_errors` collapses
*every* `ValueError` to a single text shape (`results.py:31-32`), and the branchable failures are
raised as **bare `ValueError`** at ~15 sites (`ocr_service.py`: `start_job` empty/exact-one
`:356,367`, `options` format/lang/columns/dpi `:439,442,447,453,461,466,472`,
`check_local_paths` `:480,487,491`, `_upload_input` `:516,521,526,535`, `_document_input`
`:545,549,554`, `_planned_input` `:580`, `write_result` `:710,712,714`, `succeeded_job` `:612`),
each funnelled through `tool_errors`. `jobs.py` and `uploads.py` define only four typed
subclasses (`QueueFullError`, `UnknownJobError`, `ServiceStuckError`, `InputRefused`
`jobs.py:108-115`, `uploads.py:363`); the codes `invalid_arguments`, `engine_option`,
`local_paths_disabled`, `needs_http`/`needs_stdio`, `upload_link_busy`/`upload_link_open`,
`unknown_upload` have **no distinguishing exception type**. To attach a stable code per code, the
plan must introduce a typed-exception taxonomy across `ocr_service.py`/`jobs.py`/`uploads.py`
(and attach codes at the direct-`ToolError` sites in `check_upload`/`create_upload_link`) while
keeping `ocr_service` free of the MCP API (ADR-0004). That taxonomy is never mentioned. Evidence:
`results.py:31-32` vs D4 and phase-02 task 3.1 ("map service exceptions to the D4 codes").

Mechanism sub-point (also Major): today failures are *raised* (`ToolError`), which yields an
error result with no `structuredContent`. FastMCP *will* carry `structuredContent` on an error
result (`fastmcp/tools/base.py:251-257` `to_mcp_result` builds `CallToolResult(structured_content
=…, is_error=True)`), so the envelope is feasible — but only by **returning**
`ToolResult(is_error=True, structured_content={"error": …})` instead of raising. The plan's wording
"Return the structured error envelope at today's branchable **raise** sites" is contradictory
(raise sites `raise`; the service can't build a `ToolResult`). The conversion point
(raise→return at the tool layer, or a shared envelope helper) is undefined. Evidence:
`results.py:19-35` context-manager raises; D4/plan.md R5.

**Major — Finding B · `engine_unavailable` (D4) has no reachable tool-error site; a client that
branches on it never fires.** Engine load and worker death are asynchronous job failures surfaced
as the `error` **text field of a *successful* `get_ocr_job` reply** (state=`failed`), not as an
`isError` tool result. `start_job` returns right after `table.submit` without loading any engine
(`ocr_service.py:389-420`); the engine is loaded only in the worker (`_engine_for` at
`ocr_service.py:879`, `_process`), and failures set `job.error` via `_fail` (`:859-862`), rendered
by `job_fields` as the `error` key (`results.py:61-62`, notes.md audit l.16). A "worker died" case
is the page-timeout/watchdog path (job failed + server must restart, `ocr_service.py:1016-1053`),
also a job error. So a contract code `engine_unavailable` delivered via the `isError`+`code`
envelope is unreachable; putting it instead on a failed job's reply would change the success wire
(R6) and is outside the error-envelope channel (kit passes error results through only when
`is_error`). Evidence: D4 table vs `ocr_service.py:879,859-862,392-420`, `results.py:61-62`.

**Major — Finding C · Making the model the single producer while `message`/summaries/raw-text are
derived prose is under-specified and couples text to structure in a fragile order.** D3 states
"`message: str` is always required" as a model field, and issue intent is "derive text and
structured representations from canonical data." But today `message` and the summary lines are
*computed from the fields* and injected by `reply()` (`results.py:114-124`,
`{**structured,"message":message}`), and `get_ocr_result` additionally returns the raw OCR text as
a second content block that is not a structured key at all (`features/get_ocr_result/tool.py:131,
138,166` with `result.text` passed through `reply(..., result.text)`). To have one class yield both
the schema (which would then require a `message` field) and the payload (via `exclude_unset`), the
builder must set `message` = the summary derived from the model's own fields, and `reply()`'s
current signature (message from `lines`) must change. The plan asserts "prose comes from the same
instance" (notes.md D3 l.82-84) but never specifies this ordering or the `reply()` contract change,
and it is exactly where text and structured content could silently diverge — the failure the issue
is trying to remove. Evidence: `results.py:114-124`, `features/get_ocr_result/tool.py:131,138,166`
vs notes.md D3 l.70-84.

**Major — Finding E · The duplicate-`start_ocr_job` mitigation contradicts the plan's own R4
consumption model.** Risk 2 (plan.md): "start_ocr_job retried after a validation failure could
duplicate a job … Mitigation: the docs state the no-blind-retry rule and reconcile from
`error.details`." This is a real hazard: if `start_ocr_job`'s reply breaks the (new) schema, the
job already ran (queued) and the kit replaces the *success* with `output_validation_failed`
(kit `validation.py`: "The tool already ran, so the original payload is kept … a client must not
retry blindly"). But R4/R5 tell the client to branch on **`isError` + `error.code` only**
("failures surface from `isError` and the code", R4; R5 "the code"). A client that does only that
cannot distinguish "started, reply invalid" from "failed, nothing started," and a naive retry
duplicates a whole book's OCR. Reconciling requires reading `details.structured_content.job_id`,
which the R4 minimal-client recipe does not require. So the mitigation works only for clients that
go beyond the documented consumption path. Evidence: plan.md Risk 2 vs R4/R5; kit `validation.py`
docstring + `output_validation_error`. (The phase-01 task 3.1 `output_validation_failed` demo is
good, but on a *throwaway* server, not on `start_ocr_job` specifically.)

**Major — Finding F · Risk 3's stated mitigation would not actually work as written.** Risk 3
(plan.md): "A strict eager-mode client rejects a shape during rollout → the R10 pre-check runs
before schemas ship," and phase-01 task 2.1 says "the eager run is the guide's pre-check proving
no plain success breaks a schema after the upgrade." At phase 01 **no tool has a schema yet**, so
the kit validator is a pass-through: `validation.py` returns the result unchanged when
`tool.output_schema is None`. The eager run therefore proves only that the 0.3→0.4 middleware is
behavior-neutral for untyped tools (true, and what the kit's guide actually means), not that no
success breaks a schema — no schema exists to break at that point. The real drift guard is the
phase-02 contract tests validating fixtures against the *advertised* schemas (task 4.3), which the
plan relies on but does not elevate into the rollout gate. Evidence: kit `validation.py`
(`if tool is None or tool.output_schema is None: return result`) vs plan.md Risk 3 and
phases/01 task 2.1 verify text. (The existing broad tool suite is also not stated to be re-run
eager *with* schemas; recommend making that a phase-02 gate so real reply paths, not only
hand-picked fixtures, are schema-checked.)

Can each step run twice: `start_ocr_job` remains non-idempotent (unchanged), and Finding E shows
the new error channel makes blind-retry unsafe unless the client reads `details`; the other five
tools are read-only/idempotent (`get_ocr_job`, `cancel_ocr_job`, `get_ocr_result` read, and the
upload tools are re-entrant by grant state). R6's parity test (task 1.2 "compare fixtures recorded
before the change against after, both engines") is sound in principle and, given the single shared
producer, bounds residual drift; that mitigation (Risk 1) does hold.

## 5. Rollout & rollback

- Deploy order is stated and sensible: kit pin + behavior-neutral pre-check (01) → typed replies
  and codes (02) → example/docs/live demo (03) → owner tags the release mx-knowledge pins
  ("Rollout & rollback"). Single merge/tag, no staged flag — acceptable at this scale.
- No data migration/backfill is correct: the document store, uploads and jobs are untouched
  ("Data: none"; the schema resource is served from `SCHEMA_FILE` unchanged, `service.py:172-186`,
  ADR-0007 respected).
- Rollback "re-pin kit v0.3.0 and revert the schema commits; clients must tolerate a missing
  `outputSchema` and missing `error.code`" is symmetric with the additive BREAKING note. The repo
  today has no cache to flush (`grep` confirms no `mcp_service_kit.cache`/`redis` import in `src/`),
  so D1's no-op claim holds.
- Coverage gaps in the "Rollout & rollback" text are the Nits below; it otherwise names order,
  absence of migration, and the undo path.

Nit — `pyproject.toml:9` currently has `fastmcp>=4.2.4` with **no upper cap**; D1 adds `<4.3`, so
confirm `uv.lock` regenerates inside the window and that nothing else in the ecosystem forces a
≥4.3 fastmcp before the pin is safe.
Nit — Rollback should also revert (or mark superseded) the `docs/decision-log.md` entries that
phase-03 task 2.2 adds (kit pin, mechanism, codes); otherwise a rolled-back release still advertises
decisions it no longer ships (phases/03 task 2.2 / D6).
Nit — `tool-contracts.md` should state the interop caveat that an MCP error result here carries
`structuredContent` alongside `isError` (kit `validation.py` shape + `fastmcp/tools/base.py:251-257`);
the MCP spec suggests `structuredContent` may be omitted on errors, so a strict client could choke —
call it out in the Migration section (D6).
Nit — notes.md audit l.28 under-lists the `input` kind enum: it says "folder, file, and the
upload/plan kinds (pdf, zip)," but `uploads.py:367` also yields `images` (IMAGES), reached via
`_planned_input` kind (`ocr_service.py:581`) — pin {folder,file,pdf,zip,images} in task 2.1.
Nit — `features/get_ocr_job/tool.py:49` compares `job.state == "succeeded"` as a string while the
reply models use the `JobState` enum (notes.md D3 l.72); align to avoid a model/producer mismatch on
the state field.

---

### Summary of findings

| # | Severity | Location | Issue |
| --- | --- | --- | --- |
| A | Major | D4 / R5 / phase-02 3.1; `results.py:31-32` | Error-code mapping has no workable mechanism: branchable failures are bare `ValueError` (≈15 sites), `tool_errors` collapses them, D4 rejects text parsing; no typed-exception taxonomy is specified, and envelope needs raise→return, not "raise sites". |
| B | Major | D4 `engine_unavailable`; `ocr_service.py:879,859-862,392-420`, `results.py:61-62` | Unreachable as a tool error: engine load/worker death are async job `error` text on a *successful* reply, so the code never fires via the isError envelope. |
| C | Major | D3 / phase-02 1.2; `results.py:114-124`, `get_ocr_result/tool.py:131,138,166` | Single-producer + derived prose (`message`, summaries, raw-text block): ordering and `reply()` contract change unspecified; risks text/structured divergence (the thing the issue removes). |
| D | Major | R6 / phase-02 1.2; `get_ocr_result/tool.py:76-90,98-120`, `check_upload/tool.py:78-88`, `create_upload_link/tool.py:59-67` | "results.py only producer of structured content" is false today; three tools build structured dicts inline and relocation isn't tasked. |
| E | Major | Risk 2 vs R4/R5 | Duplicate-`start_ocr_job` mitigation contradicts R4's isError+code-only consumption; reconcile needs `details`, which the minimal-client path skips. |
| F | Major | Risk 3 / phase-01 2.1 | Risk 3's mitigation can't work at phase 01: with no schemas the kit validator passes through; the real guard (schema validation) lives in phase-02 fixtures only. |
| — | Nit | `pyproject.toml:9` | No fastmcp upper cap today; confirm lock stays inside `<4.3`. |
| — | Nit | phase-03 2.2 / D6 | Rollback must also revert the decision-log entries added in task 2.2. |
| — | Nit | D6 / Migration section | Document the isError+structuredContent interop caveat. |
| — | Nit | notes.md audit l.28 / task 2.1 | `input` enum under-lists `images`; pin {folder,file,pdf,zip,images}. |
| — | Nit | `get_ocr_job/tool.py:49` | String state compare vs `JobState` enum in models. |
