# Design review (zoom-out, re-check round) · Discoverable, typed MCP tool contracts

Reviewed: `docs/plans/2026-12-11-typed-tool-contracts/` (plan.md, phases 01–03, notes.md) against
repo source (`src/scanscribe_mcp/`), the installed FastMCP 4.2.4, and ADR-0001/0004/0007. Kit in the
environment is still 0.3.0; v0.4.0 claims are verified against the tag only (notes.md#d1).

## Root cause / simplicity / placement / rollout — overall read

- **Root cause (Q1): fixed, not symptom.** The Why's cause is "no advertised `outputSchema` →
  no validation → clients hardcode shapes." Explicit `output_schema=` restores discovery and
  activates the kit validator, which fixes both halves. Verified the D2 mechanism against installed
  FastMCP: a `ToolResult`-returning handler derives no schema, and explicit `output_schema=` is the
  supported combination. No finding.
- **Simplicity (Q2): the design is the smallest that keeps R6 parity.** Returning the model instead
  would force absent fields to `null` and regenerate content (losing the crafted prose and
  `get_ocr_result`'s raw-text block) — confirmed in `tools/base.py` `_serialize_to_jsonable`/
  `_convert_to_content`. The 3-transport × 2-mode × 2-engine matrix matches the issue's stated
  scope (both transports, both modes), not future-proofing. No gold-plating found.
- **Rollout order + phase-02 both-modes gate (Q2b): executable.** Phase 01 pins 0.4.0 and runs the
  suite eager+dynamic with schemas absent (validator is a pass-through → proves the pin is
  behaviour-neutral), phase 02 adds schemas and reruns the whole suite in both modes as the real
  strict-client guard (the live kit validator rejects any non-conforming success). This ordering is
  sound and the gate is real. Release is tagged only in phase 03, so main is never deployed in a
  half-typed state. No finding here.
- **Error-envelope reachability: confirmed (de-risks D4).** An `is_error` `ToolResult` does carry
  `structured_content` to the wire (`tools/base.py:249-257`), and the object-schema pass leaves it
  untouched (`:565-571`), so returning `ToolResult(is_error=True, structured_content={"error":…})`
  reaches clients with both the flag and the envelope. The D4 mechanism works.

## Findings

### Major

1. **D4 / R5 — the "branchable failures" boundary is not exhaustive, and one synchronous, retry-relevant
   failure is left text-only.** Location: `plan.md` D4 + `notes.md#d4` code table and its "Not codes"
   list. The code table omits `ServiceStuckError` (raised in `ocr_service.py:106`, `:389-391`,
   synchronously inside `start_job`'s admission lock, caller-safe — `STUCK_MESSAGE` holds no path). It is a
   `ValueError` subclass structurally identical to the already-coded `QueueFullError`
   (`jobs.py:108,148`) and is precisely a *do-not-blindly-retry* condition (server needs restart), so
   excluding it while including `queue_full` is inconsistent. It is also not covered by the "Not codes"
   rule, which defers only *asynchronous* engine/worker failures (job-state text), not this. Two more
   synchronous caller-facing `ValueError`s are similarly unmapped and undeclared-text-only:
   `succeeded_job` "no result: it is <state>" (`ocr_service.py:608-612`, reached by `get_ocr_result`
   on a non-succeeded/failed job — the analogue of `unknown_job` but for the wrong-state case) and
   out-of-range page ranges (`ocr_service.py:148-149`). With the full exception→code decision
   unfrozen, phase 02 task 3.1 cannot be implemented or reviewed against R5 deterministically.
   Evidence: R5 says branchable failures MUST carry a stable code; `notes.md#d4` neither codes these
   nor declares them text-only.

2. **Simplicity / placement / Risk R5 — the single all-optional `get_ocr_result` model removes the
   schema-as-guard it grants every other tool, and R5's mitigation is a deferral, not a control.**
   Location: `plan.md` D3 / Terms / Risk 5; `notes.md#d3`; `features/get_ocr_result/tool.py`.
   For single-shape tools the required fields (`job_id`, `message`, …) plus `exclude_unset` give a genuine
   runtime guard: a builder that drops a required key dumps without it and the kit rejects it.
   `get_ocr_result` cannot have that guard, because its read-only fields (`first_page`, `last_page`,
   `inline`, `text`, `next_first_page`) must stay optional so the write branch can omit them
   (`tool.py:98-120` vs `:76-90`). The advertised schema therefore accepts a read reply missing them or a
   write reply carrying them, so R2's "validates" is a weak check for this one tool, and the Risk-5
   mitigation ("descriptions name each engine + a later minor may split models") defers the fix. Only
   the migration-time R6 parity fixtures (`notes.md#d3`) guard a wrong-shape reply, not ongoing CI.
   A smaller/stronger alternative is available and consistent with D2 (explicit schemas): emit a two-model
   `anyOf` `output_schema`, or add a contract test asserting each reply's present-field set matches its
   branch, so R5 actually holds for `get_ocr_result`.

3. **Placement — D4 moves error construction out of the one shared mapper without naming a replacement.**
   Location: `plan.md` D4 / `notes.md#d4` ("the tool layer catches the mapped classes and returns");
   `results.py:19-35`. Today every tool funnels errors through a single context manager
   (`tool_errors`) reused by all six tools. D4 changes the mapped classes to be *returned* as
   `ToolResult(is_error=True)` — a context manager that raises can't do that — but does not say a single
   helper owns the new exception→code→`ToolResult` mapping. As written it invites a per-tool
   `try/except` in each of the six `features/*/tool.py`, diverging from the plan's own R6/D3 principle
   ("one place that serializes replies"). Pin one shared mapper in `results.py` (a sibling of
   `tool_errors`) and task it explicitly.

### Nit

- **R4 pins `error.details.structured_content` before it is observed.** Kit 0.4.0 is not installed
  (verified: env is 0.3.0; notes.md#d1 checked against the tag only); phase-01 task 3.1 only checks
  "the original payload in `error.details`." Phase 03 then hard-codes the dotted path in the example.
  Soften R4 to "from the validation-failure `error.details`" until task 3.1 confirms the exact key.
- **Client must skip schema validation on `isError`.** An error result's `structuredContent` is
  `{"error":…}` and intentionally does not match the success schema; phase-03 task 1.1 ("validate
  `jsonschema`, branch on `isError`") and `docs/tool-contracts.md` must validate only non-error
  results, or a strict consumer false-fails (notes.md#d6 flags the interop caveat but not the recipe).
- **Rollout rollback under-specifies the FastMCP cap.** `plan.md` "Rollout & rollback" names only
  "re-pin kit v0.3.0, revert the schema commits," not the `fastmcp>=4.2.4,<4.3` cap added by D1 /
  phase-01 task 1.1 in `pyproject.toml`; say whether it stays or reverts so a rollback resolves cleanly.

## Risks coverage (focus a) — verdict

- "reply model drifts → validation_failed": **works** — producer is the model itself, and the active
  kit validator runs on every success in the full suite (both engines/modes) and on the fixtures.
- "duplicate `start_ocr_job` on validation-failed retry": **works**, contingent on R4's details path
  (see Nit).
- "strict eager client rejects a shape during rollout": **works** — phase-02 both-modes-with-schemas
  gate is the real guard and is executable.
- "FastMCP 4.3 breaks kit hooks": **works** — cap keeps resolution inside the audited window.
- "engine-conditional fields make the shared model loose": **does not work as stated** — see Major 2.
