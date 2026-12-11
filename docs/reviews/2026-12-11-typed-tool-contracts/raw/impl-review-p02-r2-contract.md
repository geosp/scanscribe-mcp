VERDICT: passed

Counts: Blockers: 0, Majors: 0, Nits: 4

# Phase 02 implementation review — contract lens (round 2)

Diff reviewed: `48e9e2a..b2765c2` (git available; diff read directly). Lens: does the code
keep every delivered promise (R1, R2, R3, R5, R6, R8, R9), every Decision rule, and reuse
what already exists. Verification run on a clean CPU checkout: `uv run pytest
tests/test_errors.py` (19 passed), the phase-02 parity/schema/parity/error-matrix tests in
`tests/test_contract.py` (all passed, ~35s), the raise-vs-return probe, and two HTTP
lifecycle matrix cells; `uv run ruff check .`, `ruff format --check .` and `uv run mypy`
all clean. No repository file was changed except this report.

## 1. Every promise, with its enforcing code and a test that fails without it

| Promise | Enforcing code | Failing test (would red if removed) |
| --- | --- | --- |
| R1 · every service tool advertises a model-derived object `outputSchema` | `output_schema=<model>.model_json_schema()` on all six: `features/start_ocr_job/tool.py:34`, `get_ocr_job/tool.py:22`, `cancel_ocr_job/tool.py:27`, `get_ocr_result/tool.py:49`, `check_upload/tool.py:22`, `create_upload_link/tool.py:20` | `test_all_six_tools_advertise_their_model_schema` (eager) and `test_the_search_entry_equals_the_eager_entry` (dynamic) |
| R1 · a field description everywhere | every field carries `Field(description=…)` in `models.py` | `test_all_six_tools_advertise_their_model_schema` would not catch a missing description; the descriptions are asserted only indirectly — see Nit-2 context, accepted by D3 |
| R1 · `input` enum pinned to folder/file/pdf/zip/images | `models.py:25` `INPUT_KINDS`, `models.py:33` `InputKind`, `JobReply.input: InputKind` (`models.py:63`) | `test_input_kinds_are_pinned_to_the_service` (`test_contract.py:70`) |
| R2 · every success reply validates (empty page, flagged pages, JSON cut at limit, over-limit, artifact, write, `files: []`, failed/expired) | `reply()` dumps `exclude_unset` (`results.py:182`); builders set exact keys | `test_every_edge_reply_validates_against_its_advertised_schema` (`test_contract.py:525`), `test_the_cut_json_reply_validates_with_text_and_next_page` (`:535`), `test_a_stray_field_makes_a_reply_fail_its_schema` (`:573`, mutation guard) |
| R2 · `get_ocr_result` read/write key-set rule | read branch sets range+text keys (`tool.py:97-107`), write sets `output_path`/`chars` only (`tool.py:79-89`) | `test_the_result_read_and_write_replies_honor_the_key_set_rule` (`test_contract.py:552`) |
| R3 · dynamic entry == eager entry (`outputSchema` incl.), proxied == direct | kit discovery + returned results | `test_the_search_entry_equals_the_eager_entry` (`:224`), `test_a_proxied_call_equals_the_direct_call` (`:243`) |
| R5 · failure never arrives as a success; coded envelope in `isError` result | `_error_result` always sets `is_error=True` (`results.py:69-79`); `tool_errors` never re-raises (`:55`); `finish` returns a success only when `call.exc is None` (`:84`) | `check()` helper + every `test_errors.py` code test; `test_an_input_driven_code_matches_direct_and_proxied` (`test_contract.py:627`) |
| R5 · unmapped failures stay text-only (R22 no paths) | `_error_result` falls through to `f"{tool} failed ({class})"` for non-`ToolProblem` (`results.py:78-79`) | `test_an_unmapped_failure_is_text_only_and_path_free` (`test_errors.py:248`) |
| R5 · one mapper, no per-tool handler | all error construction in `results.py`; tools never write `is_error=`/`structured_content=` or `raise ToolError` | `test_the_error_mapper_lives_in_exactly_one_module` (`test_errors.py:344`) |
| R5 · a raised `ToolError` and a returned error look identical | `_error_result` maps a caught `ToolError` to `ToolResult(content=str(exc), is_error=True)` (`results.py:75-77`) | `test_a_raised_toolerror_and_a_returned_error_look_identical` (`test_errors.py:303`, via `error_probe.py`) |
| R6 · success wire unchanged (`exclude_unset`, prose from same instance) | `reply()` mirrors `message` from the model (`results.py:182-183`); every tool sets `message` on the model instance before `reply` | `test_reply_payloads_keep_key_for_key_parity` (`test_contract.py:57`) |
| R8 · bearer rejection + hidden-tool rules unchanged, both modes | auth + discovery config untouched by the diff | `test_bearer_rejection_and_hidden_tool_rules_are_unchanged` (`test_contract.py:728`) |
| R9 · engine-free fakes, both modes, subprocess too | launchers inject `FakeEngineFactory` (`tests/stdio_launcher.py:30`, `tests/http_launcher.py:34`) | `test_a_lifecycle_runs_in_every_matrix_cell` (4 transports × 2 modes) |

Decision rules:
- D2 (`output_schema=` with `ToolResult` handlers; kit validates successes, passes errors): every
  handler is `-> ToolResult` with explicit `output_schema=`; the error envelope reaches the client
  un-mangled in every error-parity test, confirming the pass-through. Enforced by the error tests
  above (if the middleware validated error payloads, the `extra="forbid"` success schema would
  reject `{"error":…}` and the tests would fail).
- D3 (`exclude_unset` dumps; one shared model; `engine` optional; `message` on the same instance):
  `reply()` (`results.py:175-186`); `JobReply.engine` defaults `None` and Paddle omits it; the parity
  goldens prove key presence matches today for both engines.
- D4 (only coded `ToolProblem` subclasses get the envelope; service stays MCP-free): `_error_result`
  gates on `isinstance(exc, ToolProblem)` (`results.py:69`); `errors.py` holds the coded classes;
  `ocr_service`/`jobs`/`uploads` raise them, not MCP types.

## 2. Universal claims, checked place by place

- **"`every` service tool advertises a schema"** — all six declare it (table above); both discovery
  paths tested. No place missed.
- **"`never` arrive as a successful structured result"** — the only success return in `finish` is the
  `call.exc is None` path (`results.py:84`); a raise inside `tool_errors` always lands in `call.exc`
  (`:55`) because it never re-raises. No failure path can produce a success. Checked in all six tools:
  each ends `return finish(call, tool)` and only sets `call.result` after building the reply.
- **"`only` the coded classes get the envelope" (the fixed M1)** — `_error_result` (`results.py:69`):
  `ToolProblem` → envelope; `ToolError` → text-only no code (`:75-77`); everything else (bare
  `ValueError`, `ValidationError`) → text-only `<tool> failed (<class>)` (`:78-79`). This is the
  correct fix and it is complete: `test_an_unmapped_value_error_is_text_only` (`test_errors.py:272`)
  drives a bare `ValueError` through the real tool and asserts `structured_content is None`. All
  remaining `raise ValueError` in `src/` (config parsing, `WorkDir.acquire`, engine-install check,
  server wiring) are startup/config-time, never reached through a tool's `tool_errors`, so none is a
  caller-facing tool failure that should be coded.
- **"`all` success payloads validate on both engines, both modes, every edge"** — `_edge_payloads`
  exercises paddle and docling and stdio and HTTP shapes; validation runs in both modes
  (`test_every_edge_reply_validates…`). A cut-JSON reply (fixed M2) is now generated (`djcut` case,
  `test_contract.py:427`, `max_inline_chars=800`) and validated in both modes
  (`test_the_cut_json_reply_validates…` asserts `inline`, non-empty `text`, `next_first_page` and
  `schema`, then validates). Both prior Majors are verified present and green.
- **"`no` tool grows its own handler"** — `test_the_error_mapper_lives_in_exactly_one_module` greps the
  whole package for `is_error=True`, `structured_content=` and `raise ToolError`; only `results.py`
  matches. Confirmed by grep across `src/`.

## 3. Observability of each promise

- **R6 parity has teeth.** `tests/fixtures/replies.json` is not present at the base commit; it is added
  in `2711a5d` *before* the model conversion commit `902b0ae` (commit order verified), so the golden is
  genuinely a pre-typed capture and the parity test is not a tautology. Volatile values are masked
  (ids, seconds, upload token) while key sets and block structure are compared (`contract_fixtures.py`).
- **Engine-free matrix.** The subprocess cells run the real server binary but inject `FakeEngineFactory`
  (verified in both launchers), so a CI box with no Paddle/PyTorch/GPU still runs the full matrix (R9).
- **Discovery parity across transports.** `discovery_pair` builds a real eager server and a real dynamic
  server per transport and compares `inputSchema`/`outputSchema`/description/title and the wire result,
  so a schema that only appears in one mode is caught.
- **Error parity across the proxy.** Error codes are compared via `wire()` (flag, text blocks, sorted
  `structured_content`, sorted meta keys), direct vs proxied — a proxy that strips `structuredContent`
  on error would fail these tests.
- **Cut-JSON branch is reachable in the test, not mocked in.** It is produced by a real over-limit JSON
  job on the fake Docling engine, not fabricated, so the branch that returns partial `text` +
  `next_first_page` + `schema` is genuinely exercised (this was the M2 gap; now closed).
- One non-observable soft spot is called out as Nit-4 below (coded-error `details` path-safety is a
  construction invariant with no dedicated assertion).

## 4. Reuse and placement

Modules/classes/functions the diff adds: `errors.py` (ToolProblem + 12 subclasses), `models.py`
(`ReplyModel`, `JobReply`, `OcrResultReply`, `UploadedFile`, `UploadStatusReply`, `UploadLinkReply`,
`INPUT_KINDS`/`Engine`/`Format`/`InputKind`), `results.py` (`_Flagged`, `_ToolCall`, reworked
`tool_errors`, `_error_result`, `finish`, `job_reply`, model-based `flagged_lines`/`job_summary`/`reply`),
plus `tests/contract_fixtures.py`, `tests/error_probe.py`, `tests/test_contract.py`, `tests/test_errors.py`.

- **Reuse of existing enums/constants:** models reuse `JobState`/`Step` (`models.py:22`) and the
  uploads `PDF`/`ZIP`/`IMAGES` constants are checked against `INPUT_KINDS`; `flagged_pages`,
  `job_fields` and `schema_fields` are kept and reused rather than duplicated; `InputRefused`
  (`uploads.py:367`) was *converted* to a `ToolProblem` instead of adding a parallel class — good.
- **Single-producer preserved:** `reply()` is the only serializer; all six tools route through
  `job_reply`/models + `finish`. `test_docling.py:254` still uses the retained `job_fields` (signature
  unchanged), so no test was forced to change assertions (R6 "existing tool tests pass with their
  assertions kept").
- **Placement:** `errors.py`/`models.py` at the package root match the D3 "one shared reply-model
  module" and the ADR-0004 MCP-free service layout; the mapper stays a sibling of `tool_errors` in
  `results.py` exactly as D4 specifies.

## Findings (all Nit; no Blocker or Major open)

- **Nit-1** — `src/scanscribe_mcp/features/get_ocr_result/tool.py:82-86` and `:103-107`. The
  "apply the JSON `schema` field and the flagged-page lists to the model" block is written twice
  (write branch, read branch). Task 1.2. Failure scenario: `OcrResultReply` later gains another
  engine-conditional field (e.g. a per-branch flag) and a maintainer updates one copy; the write and
  read replies then disagree on key presence and only one branch ships it. No current requirement
  breaks; it is internal duplication. (A one-line helper taking `(m, schema_field, flagged)` would
  collapse both.)
- **Nit-2** — `src/scanscribe_mcp/models.py:25` (`INPUT_KINDS` tuple) and `:33` (`InputKind` Literal)
  state the same five values twice. R1 / task 2.1. Drift is caught — `test_input_kinds_are_pinned_to_the_service`
  (`test_contract.py:70`) pins advertised enum == `INPUT_KINDS` == the uploads constants — so this is a
  maintainability duplication, not a contract gap. (Deriving `InputKind` from `INPUT_KINDS`, or vice
  versa, would remove the second copy.)
- **Nit-3** — `src/scanscribe_mcp/results.py:75-77`: the `isinstance(exc, ToolError)` branch in
  `_error_result` has zero `src` raisers (tools now raise `ToolProblem`s), so it is defensive-only.
  Consistent with the accepted N5 pattern and probe-covered by
  `test_a_raised_toolerror_and_a_returned_error_look_identical` (`test_errors.py:303`) against
  `error_probe.py`, which proves the raised-vs-returned wire shape it reproduces. Task 3.2. Flagged
  only for completeness.
- **Nit-4** — `src/scanscribe_mcp/results.py:72-73` injects `exc.details` into the coded-error envelope,
  and `test_an_unmapped_failure_is_text_only_and_path_free` (`test_errors.py:248`) only asserts path-
  freeness for the *unmapped text-only* branch. R5/D4/R22: no test asserts a *coded* error's `details`
  is path-free. Currently safe by construction (every `details=` site holds an id or an int limit —
  `jobs.py` `job_id`/`max_queued`, `uploads.py` `max_links`), so no leak today. Failure scenario if a
  future raise adds a `details={"path": …}`: an absolute server path reaches `error.details` with no
  failing test. Would expose it: a parametrized assertion over the D4 codes that the returned
  `structured_content["error"]` contains no `/` path, run in `test_errors.py`.

## Note on the two prior Majors (verified fixed, not re-raised)

- **M1 (mapper scope):** fixed in `eb3c79c`; `_error_result` gates the envelope on
  `isinstance(exc, ToolProblem)` (`results.py:69`) and `test_an_unmapped_value_error_is_text_only`
  confirms a bare `ValueError` stays text-only with no `structured_content`. Correct and complete.
- **M2 (cut-JSON never validated):** fixed in `eb3c79c`; the cut-JSON reply is now generated as a real
  edge payload (`test_contract.py:427`) and validated in both modes
  (`test_the_cut_json_reply_validates_with_text_and_next_page`). Correct and complete.
