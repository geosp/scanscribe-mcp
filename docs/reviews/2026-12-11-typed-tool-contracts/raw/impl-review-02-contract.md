Review of phase 02 contract lens.

Scope: `git -C ... diff 48e9e2a..588fde2` (frozen, HEAD=588fde2, tree clean). Contract = phase 02
`phases/02-typed-replies.md`, plan `plan.md` (D1–D6, R1–R10), `notes.md`, AGENTS.md, ADR-0001…0007.

# 1. Promise-by-promise enforcement map

| Promise | Enforcing code | Test that fails without it |
| --- | --- | --- |
| R1 every tool typed object schema, never a bare `{}` | each tool declares `output_schema=<model>.model_json_schema()` (start_ocr_job/tool.py:35-38, get_ocr_job/tool.py:21, cancel_ocr_job/tool.py:28-31, get_ocr_result/tool.py:47-50, check_upload/tool.py:21, create_upload_link/tool.py:19); concrete fields + `extra="forbid"` (models.py:37,49) | `test_all_six_tools_advertise_their_model_schema` (test_contract.py:77) asserts each advertised schema's `type=="object"` and its properties/required match the model |
| R1 field description everywhere / `input` enum pinned | `Field(description=…)` on every model field (models.py); `InputKind`/`INPUT_KINDS` (models.py:25,30) | `test_input_kinds_are_pinned_to_the_service` (test_contract.py:70) |
| R2 every success validates on both engines at edges, both modes | success serialized via `reply()` dump `exclude_unset` (results.py:170-181); edge payloads built by real tools | `test_every_edge_reply_validates_against_its_advertised_schema` (test_contract.py:513), `test_a_stray_field_makes_a_reply_fail_its_schema` (:545) — BUT see finding 2 (JSON-cut branch not in any fixture) |
| R2 read/write key-set rule | read builder sets first/last/next_first_page/inline/text (get_ocr_result/tool.py:96-101); write builder sets output_path/chars only (:79-92) | `test_the_result_read_and_write_replies_honor_the_key_set_rule` (test_contract.py:523) |
| R3 search entry == eager entry incl. outputSchema; proxied == direct (content/structured/isError/_meta) | tools advertise schemas; FastMCP proxy passthrough | `test_the_search_entry_equals_the_eager_entry` (:223), `test_a_proxied_call_equals_the_direct_call` (:242), `wire()` (:189) |
| R5 failures stay `isError`, gain stable code, text kept, no paths | `tool_errors` returns rather than raises; `_error_result` envelope (results.py:58-74); coded exceptions in errors.py + service layer (ocr_service.py/jobs.py/uploads.py) | `test_unknown_job_maps_to_a_code…` (test_errors.py:61), the code tests (:69-232), `test_the_code_set_is_the_documented_one_and_unique` (:289) — see finding 1 for one uncovered mislabel |
| R5 unmapped stays text-only `<tool> failed (Class)` | `_error_result` else-branch (results.py:73-74) | `test_an_unmapped_failure_is_text_only_and_path_free` (test_errors.py:237) — but only with RuntimeError; see finding 1 |
| R5 raise vs return identical on the wire | `error_probe.py` two tools | `test_a_raised_toolerror_and_a_returned_error_look_identical` (test_errors.py:270) |
| R5 each code equal direct vs proxied | shared mapper, no per-tool handler | `test_an_input_driven_code_matches_direct_and_proxied` (:598), service_stuck/queue_full (:611), job_not_ready (:638), upload-link (:677), `test_the_error_mapper_lives_in_exactly_one_module` (:311) |
| R6 success wire unchanged (exclude_unset keys, prose from same instance) | `reply()` `model_dump(mode="json", exclude_unset=True, by_alias=True)` + message from model (results.py:170-181); prose derived from the model instance (`job_summary`/`flagged_lines` take the model, results.py:137-167) | `test_reply_payloads_keep_key_for_key_parity` (test_contract.py:57) vs `tests/fixtures/replies.json` recorded pre-change |
| R8 bearer/hidden/limits/stdio trust unchanged | auth & limit code untouched; coded exceptions preserve the same checks | `test_bearer_rejection_and_hidden_tool_rules_are_unchanged` (test_contract.py:699) |
| R9 contract tests on fakes, no GPU/Paddle/PyTorch | every matrix cell injects fake factories; mode via harness config not env | `test_a_lifecycle_runs_in_every_matrix_cell` (test_contract.py:149); the whole contract suite imports only `tests/fakes` |

# 2. Universal-claim checks

- R6 "only the keys the current code sets, everywhere": traced every reply construction. `job_fields`→`JobReply` (start/get/cancel), `OcrResultReply` read & write, `UploadStatusReply`, `UploadLinkReply` all reach `reply()` → `exclude_unset` (results.py:177). `flagged_pages` still emits both keys only for a Docling-succeeded job (results.py:127-134), so empty-list vs omitted matches the pre-change dict (fixtures `docling_result`, `http_result_over` confirm). No success path bypasses `reply()`.
- R5 "no server path in it / details never holds paths": details used only as `{job_id}` (jobs.py:292-294) and `{max_queued}` (jobs.py:142-146); messages are the caller-facing strings carried over from the old `ToolError(str(exc))`; unmapped branch logs by class and returns generic text (results.py:73-74). No new path leak vs old.
- D4 "no per-tool `try/except`, one mapper, no `raise ToolError` in src": grep over `src/` shows `is_error=True`/`structured_content=`/`raise ToolError` only in `results.py` (verified), enforced by test_errors.py:311.
- "every synchronous caller-facing ValueError becomes a coded subclass" — **violated in one place**, see finding 1.

# 3. Observability gaps

- A `ValueError` that carries no code cannot be distinguished from a `ToolProblem` by the mapper, and the "unmapped stays text-only" test only drives a `RuntimeError`, so the false-green is invisible — finding 1.
- The JSON reply shape that returns a partial document inline (`text` present **and** `next_first_page` present **and** `schema` present) is produced by exactly one branch and is never driven by any fixture — finding 2.

# 4. Reuse / placement

- `errors.py` consolidates the previously scattered `QueueFullError`/`UnknownJobError` (jobs.py), `ServiceStuckError` (ocr_service.py) and `InputRefused` (uploads.py) into one `ValueError`+code family; the old import sites are kept working by re-export. Good consolidation, no duplicate kept alive.
- `job_reply` (results.py:122) is the single funnel from `job_fields` to `JobReply`; the three job tools share it. `flagged_lines`/`job_summary` now take the model (D3). No new duplicate of that logic.
- `OcrResultReply` uses `alias="schema"` with `by_alias=True` dumps (models.py:147-150, results.py:177) so the `schema` key is preserved without a parallel dict — correct reuse of one model for schema and dump.
- Nit-level: the mapper relabels any non-coded `ValueError` (finding 1) and any pydantic `ValidationError` (also a `ValueError`) raised during model construction as `invalid_arguments`, which can mask an internal bug — same root cause as finding 1.

# Findings

## F1 — Major — D4 / R5
**Location:** `src/scanscribe_mcp/uploads.py:99` and `src/scanscribe_mcp/results.py:60-63`.
**What:** `_error_result` builds the coded envelope for *any* `ValueError`, defaulting the code to `invalid_arguments` (`getattr(exc, "code", "invalid_arguments")`; `errors.ToolProblem.code = "invalid_arguments"`). D4 states "every synchronous, caller-facing `ValueError`" gets its own stable code and that unmapped failures keep the *text-only* shape. `UploadLinks.create` still raises a **bare** `ValueError("too many open upload links; wait for some to expire")` — a synchronous, caller-facing, retry-later condition (the queue-capacity analogue `queue_full` *did* get a code). Because it is a bare `ValueError`, the mapper silently tags it `invalid_arguments`.
**Failure scenario:** HTTP server at `upload_link_max_active`; a client calls `create_upload_link` while the link cap is reached. The tool returns `isError:true` with `structuredContent.error.code == "invalid_arguments"`. A deterministic consumer that branches on the code (the whole point of R5) treats a transient capacity limit as a caller argument mistake and does not retry — the wrong recovery.
**Evidence:** results.py:60 `if isinstance(exc, ValueError):` / :63 default; uploads.py:99 bare `raise ValueError`; errors.py:17 base default. The existing `tests/test_upload_tools.py:44` only matches the *text* through the client-side `ToolError`, so it passes and hides the wrong code.
**Test that would expose it:** drive `create_upload_link` past `upload_link_max_active` and assert `result.structured_content["error"]["code"]` equals a retryable/limit code (or that no `code`/`structuredContent` is present) — today it yields `invalid_arguments`.
**Proposed action:** Fix — convert `uploads.py:99` to a coded `ToolProblem` (its own code, e.g. a retry/limit code; codes are added never removed), and optionally gate the mapper on `isinstance(exc, ToolProblem)` so future bare `ValueError`s fall to the text-only branch as D4 intends. (May Contest only if the owner accepts `invalid_arguments` as an acceptable bucket for this limit.)

## F2 — Major — R2 / task 4.3
**Location:** `tests/contract_fixtures.py:211-213`, `tests/test_contract.py:417` (both JSON cases use `max_inline_chars=200`); branch not exercised: `src/scanscribe_mcp/features/get_ocr_result/tool.py:119`.
**What:** R2's second scenario is "a JSON job **cut at the inline limit** … including `next_first_page` and `schema`", and task 4.3 lists a "JSON job cut at the limit" fixture. The only tool branch that returns `text` present **and** `next_first_page` non-null is the JSON-cut branch (tool.py:119). Both JSON fixtures set `max_inline_chars=200`, which is below a single page's JSON document (≈430–450 chars in the fakes), so `json_fit` returns count=0 and the recorded replies fall to the *zero-fit* branch (`text:null`, `next_first_page:null`) — see fixtures `docling_result_json` and `http_result_json`. The cut-inline JSON reply (partial `text` + non-null `next_first_page` + `schema` + `inline:true`) is therefore never validated against the advertised schema and never parity-checked.
**Failure scenario:** the typed rewrite of `get_ocr_result` changes that branch (e.g. drops `chars`, changes the "cut … continue with first_page=" wording, or forgets `schema`) — every contract/parity/schema test still passes, because no fixture drives it. R2 scenario 2 is false-green.
**Evidence:** fixtures `docling_result_json`/`http_result_json` both show `"next_first_page": null, "text": null`; the non-JSON whole-request path always sets `next_first_page=None` (ocr_service.py:670), so the text-present+next_first_page-present shape exists only for JSON. `contract_fixtures.py:211` even states the intent "cut it at the limit so it reports next_first_page inline", which limit=200 fails to achieve.
**Test that would expose it:** add a Docling JSON case with `max_inline_chars` tuned so 1..n-1 pages fit (≈ one-page document length +1, but below the whole), producing `text` present + `next_first_page` non-null + `schema`, and assert it validates and is parity-recorded.
**Proposed action:** Fix.

## F3 — Nit — D4/R6
**Location:** `src/scanscribe_mcp/jobs.py:21`.
`__all__ = ["QueueFullError", "UnknownJobError"]` truncates `jobs.py`'s advertised public API to two names although the module exports `Job`, `JobState`, `Step`, `JobTable`, `FINAL_STATES`, etc.; no star-imports exist (grep) so there is no runtime effect, but it misdocuments the module's surface (the two re-exports exist only to satisfy the F401 re-export lint).

## F4 — Nit — D3/R2
**Location:** `src/scanscribe_mcp/results.py:60` (same predicate as F1).
Because the mapper keys on `isinstance(exc, ValueError)` and `pydantic.ValidationError` is a `ValueError`, a model-construction failure inside a tool — e.g. a `job.input.kind` outside `InputKind`, which would trip `extra="forbid"`/the enum at `results.py:124` — is silently reported as an `invalid_arguments` error rather than surfacing as a server bug. All real kinds are inside the enum today, so it is latent.

## F5 — Nit — R6/task 1.2
**Location:** `tests/contract_fixtures.py` (`_paddle_stdio`).
Notes' edge-fixture list (D3/D5) includes an *expired* job reply, and the matrix drives an expired job (test_contract.py:310-323) for schema validation, but `contract_fixtures.capture` records only a *failed* job (`paddle_failed`) for parity, not an expired one. The expired key set mirrors failed (state + error), so the parity risk is low, but the named edge is not parity-covered.

VERDICT: CHANGES-REQUESTED
