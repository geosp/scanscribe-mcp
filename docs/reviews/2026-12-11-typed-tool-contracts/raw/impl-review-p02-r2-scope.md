VERDICT: passed
Blockers: 0, Majors: 0, Nits: 6

# Scope-lens implementation review — phase 02 (typed replies and error codes), round 2

Reviewer lens: scope. Does each mechanism hold at the scope the plan promises, and do parts
that are correct alone stay correct together?

Repository: `/home/geo/develop/projects/scanscribe-mcp`. Diff reviewed:
`48e9e2af..b2765c22`. Git was available; I diffed and read the changed sources/tests, and ran
the phase-02 test files to confirm the two prior-round Majors are genuinely fixed and nothing
regressed.

## Fix verification (the two round-1 Majors)

**M1 (envelope for coded `ToolProblem` subclasses only, not any `ValueError`) — fixed and complete.**
`results.py:_error_result` now branches `isinstance(exc, ToolProblem)` first (envelope with
`code`+`details`), then `isinstance(exc, ToolError)`, then the text-only
`"<tool> failed (<class>)"` fallback (results.py:60-92). A bare `ValueError` is neither a
`ToolProblem` nor a `ToolError`, so it falls to the text-only branch — proven by
`test_errors.py::test_an_unmapped_value_error_is_text_only` (asserts `structured_content is None`
and `content[0].text == "start_ocr_job failed (ValueError)"`). `test_an_unmapped_failure_is_text_only_and_path_free`
covers the non-`ValueError` path. `InputRefused` was correctly re-based on `ToolProblem` with
`code = "invalid_arguments"` (uploads.py:367-369) so it now reaches the client coded, which is an
improvement and does not regress the unmapped rule. `test_errors.py` (19 tests) passes.

**M2 (truncated-JSON reply was never validated) — fixed and complete.**
`test_contract.py::test_the_cut_json_reply_validates_with_text_and_next_page` drives a whole
`format=json` docling job at `max_inline_chars=800` so the service returns the *cut* branch
(`result.text is not None and result.next_first_page is not None`, get_ocr_result/tool.py:96-106),
asserts `inline`, non-null `text`, non-null `next_first_page`, the `schema` URI, and runs
`jsonschema.validate` against the advertised schema in **both** modes. The same branch is added to
`_edge_payloads` (`djcut`, max_inline_chars=800, test_contract.py:427-437) so the general edge
validator also covers it. Confirmed the branch is reached (the asserts would fail otherwise).
`test_contract.py` (inproc subset + service_stuck/bearer/lifecycle cells) passes.

## Scope mechanism walk (create / reset / check)

- **`tool_errors` / `_ToolCall` (the guard + per-call result/exc stash):** a fresh `_ToolCall()`
  is constructed inside the `@contextmanager` generator on every call (results.py:39-44), so the
  success/exc state is **per call**, never shared across calls. Correct scope. The `except Exception`
  swallows and stashes (never re-raises), so a failure becomes a *returned* `ToolResult(is_error=True)`
  as D4 requires; `asyncio.CancelledError` (a `BaseException`) is not caught, so cancellation still
  propagates correctly past `finish`.
- **`finish` invariant:** `assert call.result is not None` only fires when the body completes
  without raising and without setting `call.result`; every guarded tool sets `call.result` as the
  last statement of its `with` body, so the assert holds. The whole body is inside the guard in
  every tool (no `return` inside the `with`), so a post-success exception can't strand state.
- **`reply()` exclude_unset + by_alias:** `message = structured["message"]` (results.py) requires
  `message` to be an *explicitly-set* field; every builder sets `message=""` at construction then
  reassigns, so `exclude_unset` keeps it. `by_alias=True` emits the `schema` alias and
  `model_json_schema()` declares the property as `schema` (verified: required sets are
  `{dpi,input,job_id,message,state}`, `{job_id,message,pages}`, the two upload-reply sets; the
  property is `schema`, not `schema_resource`). `extra="forbid"` emits `additionalProperties:false`,
  which is what gives `test_a_stray_field_makes_a_reply_fail_its_schema` teeth.
- **limits/counters:** `QueueFullError` detail is `{"max_queued": self.max_queued}` (per-queue
  config, jobs.py:145), `OpenLinksExceededError` detail is `{"max_links": self.max_links}`
  (per-link-table, checked after `_purge()` in uploads.py:97-102), `UnknownJobError` detail is
  `{"job_id": job_id}` (per-call). All checked at the scope D4's table promises.
- **`wait_s` deadline windows** in `get_ocr_job`/`check_upload` are computed per call; the polling
  loops moved *inside* the guard (get_ocr_job/tool.py:40-51, check_upload/tool.py:46-52) without
  changing the window logic — the only scope change is that a mid-loop service raise is now mapped
  instead of crashing, which is correct.
- **engine×mode×transport parity scope:** `SIX_TOOLS` advertised schemas are static
  `model_json_schema()` values, so they are engine-invariant by construction; `test_all_six_tools_
  advertise_their_schema` runs one engine, which is sufficient. R2/R3/R5 properties are exercised
  across both engines, both modes and both transports as promised (matrix cells, discovery pair,
  edge payloads).

## Combined-mechanism checks that stay correct

- `tool_errors` catch-everything + `reply()` KeyError: a builder that forgot `message` raises inside
  the guard and becomes a text-only error, not a leak. Correct.
- `flagged_pages` returns a non-empty dict `{truncated_pages:[], unreadable_pages:[]}` for any
  succeeded docling job; the new `if flagged:` guards (get_ocr_result/tool.py) then *set both keys*
  (including empty lists), matching today's `**flagged`, so empty-flag docling replies keep both
  keys present — consistent across read and write and visible in `docling_result_json`.
- read/write branch key sets on the merged `OcrResultReply`: the read builder always sets
  `first_page/last_page/next_first_page/inline/text` (present nulls), the write builder sets only
  `output_path/chars`; `test_the_result_read_and_write_replies_honor_the_key_set_rule` guards the
  high-risk cross-branch keys in both modes.
- `start_ocr_job` now reads the summary prose from `fields.*` instead of `options.*`; these are
  equal (job_fields sets dpi/format/lang/columns from options), so the summary text is unchanged
  (confirmed in the start fixtures).

## Findings

**N1 (Nit).** `test_errors.py:197 test_too_many_open_links_is_open_links_exceeded` + `test_contract.py`
— the `open_links_exceeded` code is the only D4 code never exercised on **both** the direct and the
proxied path (task 4.4: "each D4 code equal on direct and proxied calls"; R5 scenario 2). Its only
test is a single in-process server in the ambient mode. Scope mismatch: the promised property is
per-code direct==proxied, tested here at single-server/single-path scope. Why it is a Nit: the
envelope is produced by one shared mapper, so direct/proxied parity is structurally code-independent
and proven for the other 11 codes; the residual risk is near zero. Test to expose: add
`open_links_exceeded` to a `discovery_pair("http", ...)` and compare `wire(direct)==wire(proxied)`
and `_code` like `test_an_input_driven_code_matches_direct_and_proxied`.

**N2 (Nit).** `ocr_service.py:393-395` (`get_ocr_result` write branch) — the `output_path` + page-range
combination now raises `InvalidArgumentsError`, and `page_range`'s out-of-range case too
(ocr_service.py:156-158), but neither specific trigger is exercised; `invalid_arguments` is only
reached via `dpi`/`columns`/format/`no-input`. R5 lists both as `invalid_arguments` triggers; the
code-level requirement (assert the code for the code) is met, so this is trigger-coverage, not a
missing code. Test to expose: `get_ocr_result(job_id=ok, output_path=..., first_page=1)` → assert
`error.code == "invalid_arguments"`.

**N3 (Nit).** `results.py:74-76` — the `isinstance(exc, ToolError)` branch in `_error_result` is now
unreachable from the six guarded tools: `test_errors.py::test_the_error_mapper_lives_in_exactly_one_module`
asserts no `raise ToolError` exists anywhere in `src/`, and FastMCP argument-coercion raises happen
outside the body. It is the only branch in the mapper with no test driving a `ToolError` through the
*guard* (the raise-vs-return parity is proven on a probe tool that is NOT guarded). Dead-but-harmless;
note for completeness. Test to expose: a guarded tool body that raises `ToolError` inside
`tool_errors` should match a text-only error result (currently only proven outside the guard).

**N4 (Nit).** `test_contract.py:551-569` — the key-set rule test checks `<=` subsets and three
absences (`url`/`inline` not in write, `output_path` not in read), not the exact present-key set the
R2 third scenario and D3 promise ("holds exactly the keys that branch sets"). Because
`extra="forbid"` only rejects *undeclared* keys, a future write reply that carried a wrong-branch
**declared** optional key (e.g. a stray `first_page` on a write reply) would pass both the schema and
this test. Scope gap between the rule's promise and the test's width. Test to expose: assert the
write reply's present keys equal exactly `{job_id,pages,message,output_path,chars}` (+ its conditionals).

**N5 (Nit).** `start_ocr_job/tool.py:74-107` (combined scope, drift-only) — `ocr.start_job` runs and
**commits the job** inside the guard before `job_reply(...)`/`reply(...)` build the response. If a
builder-time exception (a model/enum drift → pydantic `ValidationError`, or the `message` KeyError)
fires after creation, `_error_result` returns a **text-only** error carrying no `job_id`, so the
client cannot reconcile the already-created job. R4's "never blindly retry — recover the id from
`error.details.structured_content`" mitigation only covers the kit's `output_validation_failed`
(validator on a returned success), not a builder-raised error, which never reaches the validator.
This is not reachable in normal operation (start_job raises before creation for queue_full/etc., and
the enum-reuse + parity tests guard model drift), so I rate it Nit and can't fully trigger it; flag it
so the engineer can confirm the reconciliation scope is the validator path only, by design. Test to
expose: monkeypatch `results.reply` to raise after a successful `start_job` and assert the client
receives no recoverable job id.

**N6 (Nit).** `contract_fixtures.py:RECORD_TMP` and the fixed `/tmp/kilo/err_*` paths in
`test_errors.py` — these are fixed (not `tmp_path`) working directories. Safe in the current run
(no xdist: `addopts = ["-p","pytester"]`, serial, one server alive per `with`), but they would race
across parallel workers and can leave stale state between runs. Minor isolation/robustness note only.

## Notes

- I did not re-raise the four already-contested items (jobs.py `__all__` re-export, expired-reply
  validation, parity fixtures not stamping mode, both-mode contract coverage).
- No Blocker or Major is open: the two round-1 Majors are correctly and completely fixed, and I found
  no new scope mismatch that changes a wire result at its promised scope.
