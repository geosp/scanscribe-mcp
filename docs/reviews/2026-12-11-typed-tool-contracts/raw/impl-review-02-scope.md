Review of phase 02 scope lens.

Scope of review: `git diff 48e9e2a..588fde2` (frozen committed revision). Requirements in scope:
R1, R2, R3, R5, R6, R8, R9; Decisions D1–D6; phase tasks 1.1–4.4. Lens: does each mechanism
hold at the scope the plan promises, and do parts correct alone stay correct together.

What holds up well (checked, not findings): the kit `OutputValidationMiddleware` skips
`is_error` results (`.venv/.../mcp_service_kit/validation.py:159`), so the new *returned* coded
error results (`isError:true` + `structuredContent.error`) pass through untouched and never collide
with the models' `extra="forbid"` success schema — the two mechanisms are individually sound and
stay sound together (D2/notes#D2 verified against the real middleware). `reply()` dumps
`mode="json", exclude_unset=True, by_alias=True` and takes `message` from the dump, so the `schema`
alias, present-nulls and absent-keys reproduce the old inline dicts key-for-key; the R6 golden
(`tests/fixtures/replies.json`, committed in `2711a5d` *before* the model change in `902b0ae`) is
replayed against the new builders over both engines and both stdio/http transports
(`tests/contract_fixtures.py:297-304`). The `input`/`state`/`step` enums, the `state is JobState.*`
comparison change, `finish()`/`tool_errors` success-vs-error routing, and the per-code direct/proxied
and bearer/hidden-tool parities are each exercised. Findings below.

---

F1 | Major | D4 + R5 + task 3.2 | shared error mapper maps every `ValueError` (not only `ToolProblem`
subclasses) to a coded envelope with an `invalid_arguments` fallback, so an *unmapped* caller-facing
failure is mislabelled as an argument error instead of staying text-only | Fix

- Location: `src/scanscribe_mcp/results.py:58-74` — `_error_result` keys on
  `isinstance(exc, ValueError)` (line 60) and picks the code with
  `getattr(exc, "code", "invalid_arguments")` (line 62-63). The base `ToolProblem.code` is itself
  `"invalid_arguments"` (`src/scanscribe_mcp/errors.py:17`).
- Requirement/decision: D4 says "One shared mapper … *catches the mapped classes* … Unmapped
  exceptions keep the text-only `<tool> failed (<Class>)` shape." notes#D4 enumerates the coded set
  as "every synchronous, caller-facing `ValueError`." Task 3.2: "Keep unmapped failures text-only
  through `tool_errors`." The plan's premise is that the mapper distinguishes the coded subclasses
  from unmapped failures; the implementation does not — it treats the whole `ValueError` domain as
  coded.
- Concrete failure scenario (reachable today): HTTP server at its active-upload-link limit. A client
  opens links up to `max_links`, then calls `create_upload_link`. `OcrService` calls
  `UploadLinks.create()`, which is unchanged and still raises a **bare** `ValueError`:
  `"too many open upload links; wait for some to expire"` (`src/scanscribe_mcp/uploads.py:96-99`).
  That exception is raised inside `create_upload_link`'s guarded body
  (`src/scanscribe_mcp/features/create_upload_link/tool.py:41`) and reaches `_error_result`. Wrong
  outcome: the client receives `isError:true` with `error.code == "invalid_arguments"` and the text in
  `error.message`, i.e. a *permanent caller-fault* code, for what is actually a retryable rate limit
  ("wait for some to expire"). D4's code table has no code for this, and a client told "don't parse
  text, branch on code" cannot distinguish "back off and retry" from "fix your arguments and never
  retry." Before the change this case was text-only `ToolError` (no misleading code).
- Second failure scenario (the plan's own mitigated risk, not covered): a reply model drifting from
  what a tool sends is planned to surface as `output_validation_failed` on the *success* reply
  (plan Risks, first bullet). But if the drift breaks model **construction** — e.g. a future/added
  `input` kind outside `INPUT_KINDS`, or any field type the model can't hold — then
  `job_reply(...)`/`OcrResultReply(...)` raises a `pydantic_core.ValidationError`, which **is a
  `ValueError` subclass** (verified: `issubclass(ValidationError, ValueError) == True` on the pinned
  pydantic 2.14.4). `tool_errors` catches it and returns `code:"invalid_arguments"` with the pydantic
  message (e.g. `Input should be 'folder', 'file', 'pdf', 'zip' or 'images'`). The drift never
  becomes a success for the kit validator to flag, and a *server-side* modeling bug is reported to
  the client as a bad-argument mistake. The plan's stated mitigation does not fire at this scope.
- Evidence: `results.py:60-63`; `uploads.py:96-99`; `errors.py:17`; the R22 "text-only, log by class"
  guarantee only protects the non-`ValueError` branch (`results.py:73-74`). `test_the_code_set_is_the_documented_one_and_unique`
  (`tests/test_errors.py:289-308`) enumerates 11 codes and there is none for the link limit; the
  only "unmapped" test drives a `RuntimeError` (`tests/test_errors.py:237-258`), never a bare
  `ValueError`, so this whole `ValueError`-but-uncoded domain is untested.
- Test that would expose it: an HTTP test that fills the upload-link table to `max_links` (or
  lowers it to 0/1) and calls `create_upload_link`, asserting the result is **either** a dedicated
  code **or** a text-only error (`structured_content is None`) — i.e. not `error.code ==
  "invalid_arguments"`; and a model-construction drift test that monkeypatches a tool to hand the
  reply builder a field value the model rejects, asserting the client does not get a caller-fault
  `invalid_arguments` code.
- Why it is a scope mismatch: the plan promised the code-assignment scope = the coded `ToolProblem`
  subclasses, with everything else text-only; the implementation's code-assignment scope = all
  `ValueError`s. Proposed action: Fix — either key the mapper on `isinstance(exc, ToolProblem)` so a
  bare/`ValidationError` falls to the text-only branch, or give the link-limit a real code (D4
  permits adding codes) and route `create()` through a `ToolProblem`. Contest is open only if the
  team accepts a generic `invalid_arguments` for a retryable limit and documents it.

---

F2 | Major | R2 scenario 2 + task 4.3 | the distinctive JSON "cut at the inline limit" reply —
`schema` present together with a non-null `next_first_page` and an inline `text` — is never produced
by any edge fixture, so R2's JSON-cut scenario is validated only in its degenerate form | Fix

- Location: edge fixtures `tests/contract_fixtures.py:212-221` (`docling_result_json`),
  `:261-274` (`http_result_json`), and `tests/test_contract.py:416-426` and `:479-493`
  (`_edge_payloads`). Every docling-JSON case is requested **whole** (`first_page`/`last_page` both
  `None`).
- Requirement: R2 — "Given a JSON job cut at the inline limit, when its paged reply is checked, then
  it validates, including `next_first_page` and `schema`." Task 4.3 lists "JSON job cut at the limit"
  as a fixture to validate.
- Why the combination is reachable but untested: `OcrService._json_result`
  (`src/scanscribe_mcp/ocr_service.py:694-720`) returns a **partial** inline document with
  `text` present and `next_first_page` set whenever at least one JSON page fits the inline limit
  (`count>0`); a JSON *range* request also yields that shape. In every fixture the inline limit is
  200 chars — too small for even one JSON page — so `count==0`, and the captured reply is the
  degenerate `text:null, next_first_page:null, inline:false` (see
  `tests/fixtures/replies.json` `docling_result_json` / `http_result_json`). Thus no fixture ever
  puts a non-null `next_first_page` and an inline `text` on the same reply as `schema`. The negative
  mutation check (`test_a_stray_field_makes_a_reply_fail_its_schema`,
  `tests/test_contract.py:544-552`) also picks a non-JSON read reply (`"text" in payload`), so the
  JSON-cut path is untested on both the positive and the mutation side.
- Concrete failure scenario: a JSON job whose single page's `json_document` exceeds the fixture limit
  produces `text:null` — so a genuine regression that, say, dropped `next_first_page` or mis-typed it
  specifically on the partial/cut JSON reply would be invisible to `test_every_edge_reply_validates_against_its_advertised_schema`,
  because no fixture takes that code path.
- Evidence: plan R2 scenario 2 wording "its paged reply … including `next_first_page` and `schema`";
  the two json fixtures both show `next_first_page: null`. Note the alternative reading — that "cut
  at the inline limit" is satisfied by the whole-request "over the inline limit, no text" reply,
  which is captured and does carry `schema` and a `next_first_page` key (null) — which is why this
  can be downgraded to Nit if the team reads the scenario that way.
- Test that would expose it: a docling fake with a `max_inline_chars` large enough for 1–2 JSON pages
  to fit, requested whole (or as a range), asserting `text is not None and next_first_page is not None
  and "schema" in structured` and `jsonschema.validate` of that reply.
- Proposed action: Fix (add the partially-fitting JSON edge to the fixture set) — Contest only under
  the degenerate reading above.

---

F3 | Nit | R6 + task 1.2 (parity scope) | the parity fixtures do not pin or assert the discovery mode
they were recorded in, so a mode-dependent content change would not be caught by re-recording.
`capture()` uses the ambient `discovery.mode` (`tests/contract_fixtures.py:96`) and
`tests/fixtures/replies.json` carries no mode stamp. Content of a direct call is mode-independent, so
the golden (recorded in `dynamic`) still matches an eager re-capture. Why Nit: parity is by
construction independent of mode; nothing guards that assumption, but nothing breaks today either.
Contest / optional.

---

F4 | Nit | R3 + R2 (server-side enforcement) | proxied (`call_tool`) success results are not
server-validated by the kit middleware, because it skips reserved tool names by outer name
(`.venv/.../mcp_service_kit/validation.py:146`). If a reply model ever drifts, a *direct* typed call
would surface `output_validation_failed` while a *proxied* call to the same tool could return the raw
drifted payload — a divergence from R3 "a proxied call must equal a direct call" that is untested. I
could not fully verify the kit's inner dispatch (whether `call_tool`'s inner call re-enters the
middleware chain), so I report it as a Nit per instructions. Correct replies are equal on both paths
and that parity *is* tested (`test_a_proxied_call_equals_the_direct_call`), and using the kit "as-is"
is a stated non-goal. Proposed action: Contest (kit-owned), or add a drift-parity test that breaks
one reply shape and asserts both paths agree.

---

F5 | Nit | task 3.2 / results.py | two small mapper-scope residuals: (a) the `isinstance(exc,
ToolError)` branch (`results.py:70-72`) is now effectively unreachable in production because no
service tool raises `ToolError` any more (all converted to typed `ToolProblem`s; grep of
`features/**` finds none) — it is exercised only on the throwaway `tests/error_probe.py` server; (b)
`finish()`'s `assert call.result is not None` (`results.py:80`) runs *outside* `tool_errors`, so a
tool that sets neither result nor raises would escape the mapper as a raw `AssertionError` rather
than the text-only `<tool> failed` shape. Neither changes observable behavior today. Contest /
optional.

---

Scope items checked and found consistent (no finding): queue-full is a per-server limit surfaced as
`queue_full` with `details.max_queued` and matched direct/proxied
(`tests/test_errors.py:85-105`, `tests/test_contract.py:611-635`); the upload-link busy/open refusals
carry `upload_link_busy`/`upload_link_open` with link scope, matched both paths
(`tests/test_contract.py:677-685`); `unknown_job`/`unknown_upload` carry `details.job_id` with the
right id; the lifecycle smoke runs every transport × discovery-mode cell through harness config, not
the environment (R9/D5, `tests/test_contract.py:94-161`); expired jobs are exercised via the
`queue_timeout_s` fixture (`tests/test_contract.py:310-323`, `jobs.py:307-312`); discovery parity
covers all six tools on both transports (`tests/test_contract.py:223-239`).

VERDICT: CHANGES-REQUESTED
