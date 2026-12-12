# Reviews · Discoverable, typed MCP tool contracts

## 2026-12-11 · design-review · whole plan · round 1 · changes-requested

Reviewed revision: `ac1010c` (planning docs commit). Reviewers: fresh reader ✅ · codebase fit ✅ ·
zoom out ✅ (raw reports in `docs/reviews/2026-12-11-typed-tool-contracts/raw/`). Policy: profile
`small` raised to `full` by `risk: rigorous` + triggers `public-contract`, `migration`; all three
lenses ran.

| ID | Sev | Lens | Finding | Resolution |
| --- | --- | --- | --- | --- |
| F1 | Blocker | fresh reader | R2 scenario uses pagination vocabulary (`inline limit`, `next_first_page`, paged reply) never introduced in the plan | fixed: Terms · pagination (R2 vocab defined) |
| F2 | Blocker | fresh reader | "registered service tool" scope ambiguous against the kit's reserved discovery tools | fixed: Terms · service tool; R1 wording |
| F3 | Major | fresh reader | core terms used unexplained: kit, `structuredContent`, `ToolResult`, engine, fixture | fixed: Terms · kit/FastMCP, structuredContent, ToolResult, engine, fixture |
| F4 | Major | fresh reader | Summary's "key-for-key identical" omits the additive-BREAKING framing and the FastMCP cap | fixed: Summary adds additive-BREAKING clause and the FastMCP cap |
| F5 | Major | codebase fit + zoom out | `get_ocr_result`'s two success shapes vs one schema undecided; `reply()`/`message` build-order unspecified | fixed: D3 merged get_ocr_result model + message build order; notes.md#d3 |
| F6 | Major | codebase fit + zoom out | error codes impossible as stated: branchable failures are bare `ValueError`s, `tool_errors` collapses them, and raises can't carry structured content — taxonomy and raise→return point unspecified | fixed: D4 typed-exception taxonomy, tool layer returns error results; notes.md#d4; phase 02 task 3.1 |
| F7 | Major | zoom out | `engine_unavailable` unreachable as a tool error (engine failure is job-state text on a success) | fixed: engine_unavailable removed from D4; failure channel documented; notes.md#d4 |
| F8 | Major | zoom out | "results.py only producer" false today; three tools build structured dicts inline, relocation untasked | fixed: What changes reworded; phase 02 task 1.2 moves the inline dicts |
| F9 | Major | zoom out | duplicate-`start_ocr_job` mitigation contradicts R4's `isError`+code-only client; reconcile needs `error.details` | fixed: R4 scenario + example reconciles from error.details; phase 03 task 1.1 |
| F10 | Major | codebase fit + zoom out | eager pre-check mis-specified: `conftest.py` strips `MCP_*` env (false green), and at phase 01 the validator is a pass-through (no schemas yet) — real guard must be the phase-02 both-modes suite | fixed: R10/phase 01 task 2.1 inject discovery via config; Risk 3 gate moved to phase-02 both-modes suite |
| F11 | Major | codebase fit | audit omits `images` input kind; the "matches production behavior" assumption false as written | fixed: notes.md#audit adds images kind; phase 02 task 2.1 pins the enum |
| F12 | Nit | codebase fit | audit: `page_images` also set for image/zip uploads | fixed: notes.md#audit page_images condition |
| F13 | Nit | codebase fit | audit: `get_ocr_result` also raises `ToolError` directly | fixed: notes.md#audit error paragraph names get_ocr_result |
| F14 | Nit | codebase fit | `engine` must stay optional in the model (Paddle replies omit it) | fixed: D3 engine stays optional |
| F15 | Nit | codebase fit | kit-validator claim checked against the tag until phase 01 installs 0.4.0 | fixed: notes.md#d1 re-check claim in phase 01 task 3.1 |
| F16 | Nit | codebase fit | "docs generated from models" needs a `test_docs.py` extension, untasked | fixed: D6 + phase 03 task 2.1 test_docs.py generation check |
| F17 | Nit | zoom out | rollback must also revert/annotate the decision-log entries of task 03/2.2 | fixed: Rollout annotates decision-log entries on rollback; phase 03 task 2.2 |
| F18 | Nit | zoom out | document the error-result `structuredContent` interop caveat in Migration | fixed: notes.md#d6 interop caveat in Migration section |
| F19 | Nit | zoom out | `get_ocr_job` compares `state` as a string; models use the enum — align | fixed: phase 02 task 1.2 enum alignment |
| F20 | Nit | fresh reader | Summary diagram's validator edge reads as gating the error path too | fixed: Summary diagram error path bypasses the validator |
| F21 | Nit | fresh reader | "verified / published today" stated 2-3 times across Summary, Why, Links | fixed: duplicate verified/published wording removed |
| F22 | — | fresh reader | R8 and R4 hold several rules each | contested: each is a single rule ("behave exactly as today" / "must be able to"); the enumerations name its scope, not extra rules (writing.md rule 3) |
| F23 | — | fresh reader | R2 and R5 have two scenarios each | accepted: writing.md rule 3 allows one bullet per scenario under one rule |
| F24 | — | fresh reader | D1-D6 and the audit defer to `notes.md` | accepted: writing.md two-layers rule — evidence and depth live in notes.md, plan.md links; reviewers were lens-scoped (fresh reader sees plan.md only by design) |

## 2026-12-11 · design-review · whole plan · round 2 · passed

Reviewed revision: `1bbc60b`. Reviewers: fresh reader ✅ · codebase fit ✅ · zoom out ✅
(full-lens re-check per policy). Raw reports in `docs/reviews/2026-12-11-typed-tool-contracts/raw/design-review-02-*.md`.
Round-1 fixes verified: all 21 resolved findings hold; the audit inventory, d4 mapping
sites and conftest handling re-checked line by line (codebase fit's "Revisions verified").

| ID | Sev | Lens | Finding | Resolution |
| --- | --- | --- | --- | --- |
| G1 | Major | fresh reader | `message` mirror and "the summary" used undefined | fixed: Terms · summary lines / `message` |
| G2 | Major | fresh reader | "stripped env" shorthand in R10 unexplained; scenario dense | fixed: R10 rewritten naming the harness switch and both failure modes |
| G3 | Major | fresh reader | R4's reconcile path rests on an unstated kit field | fixed: R4 takes the key from phase-01 task 3.1's observation; Details: notes.md#d6 recipe |
| G4 | Major | fresh reader | D3 sentences unreadable | fixed: Terms definitions + summary/message wording unified |
| G5 | Major | codebase fit | notes.md#d5 still prescribed the env route (fix not propagated) | fixed: notes.md#d5 rewritten to the switch |
| G6 | Major | codebase fit | `--tool-discovery` reaches neither test launcher; the in-process helpers have no switch — the eager cells could not run | fixed: phase-01 task 2.1 adds `tool_discovery` params to the helpers and a launcher flag, smoke-tested before 2.2 uses them |
| G7 | Major | zoom out | D4's coded set non-exhaustive: stuck-service, wrong-state fetch, page ranges uncoded and undeclared | fixed: notes.md#d4 now enumerates all synchronous caller-facing failures (`service_stuck`, `job_not_ready`, ranges under `invalid_arguments`) |
| G8 | Major | zoom out | merged `get_ocr_result` model loses the required-field guard | fixed: R2 scenario 3 key-set test; Risks entry; notes.md#d3 |
| G9 | Major | zoom out | no named owner for exception→envelope mapping | fixed: D4/notes.md#d4 name one shared `results.py` mapper; phase-02 task 3.1 grep-verified |
| G10 | Nit | fresh reader | Summary envelope abbreviated vs the full shape | fixed: Summary shows `{code, message, details?}` |
| G11 | Nit | fresh reader | "strict clients begin validating" stated in Summary and What changes | fixed: kept in Summary only |
| G12 | Nit | fresh reader | What-changes cites R6 for the single-serializer claim | fixed: cites D3 |
| G13 | Nit | fresh reader | harness config used before D5 defines it | accepted: D5 is in-plan; R10 now names the concrete phase-01 task |
| G14 | Nit | codebase fit | d4 table: busy/open conditions swapped | fixed in notes.md#d4 |
| G15 | Nit | codebase fit | d4 mechanism categories didn't line up with codes | fixed: categories dropped, table is the list |
| G16 | Nit | codebase fit | `needs_stdio` had no site | fixed: table now has `needs_http` + `local_paths_disabled` only |
| G17 | Nit | codebase fit | example should mirror the in-house demo-client pattern | fixed: phase-03 task 1.1 |
| G18 | Nit | codebase fit | live demo must use generated inputs (book-material rule) | fixed: phase-03 task 3.1 |
| G19 | Nit | zoom out | R4 pinned `error.details.structured_content` before observation | fixed: key fixed by task 3.1 (same fix as G3) |
| G20 | Nit | zoom out | recipe must validate only non-error results | fixed: notes.md#d6 and phase-03 task 1.1 |
| G21 | Nit | zoom out | rollback didn't say what happens to the FastMCP cap | fixed: Rollout states it stays (kit 0.3.0 accepts the window) |

## 2026-12-11 · approved · whole plan

`gate approve` PASSed (no waiver). Owner approval recorded. All three phases (01, 02, 03) had
`design_review: passed` from round 2, so approving the plan approves all three phases. Plan and
phase `status` set to `approved`.

## 2026-12-11 · impl-review · phase 01 · round 1 · changes-requested

Reviewed revision: `6fe4a3a` (diff base `14529a1`). Reviewers: contract ✅ · failure ✅ · scope ✅
(policy `full`: risk `rigorous` + triggers raise the `small` profile to every lens; raw reports in
`docs/reviews/2026-12-11-typed-tool-contracts/raw/impl-review-01-{contract,failure,scope}.md`).
Mechanical check: `plan-tool check` 0 errors/0 warnings; all phase-01 tasks ticked; R10 defined and
has a scenario; every `delivers` requirement defined. The coordinator separately ran the full suite
in both modes (338 passed each) and `ruff`/`format`/`mypy`/`sync_agents` clean; reviewers could not
execute `git`/`pytest` (sandbox denies), so run-outcome findings are reported as such.

Findings merged across the three lenses (duplicate raises collapsed):

| ID | Sev | Lens(es) | Concern | Finding | Resolution |
| --- | --- | --- | --- | --- | --- |
| F1 | Major | contract + scope | R10 / 2.2 | Ambient `pytest --tool-discovery eager` is never exercised: every smoke case passes an explicit mode and every mode-aware test branches on `discovery.mode`, so a broken conftest→global→harness/launcher path would false-green an eager run | fixed: ambient no-flag cases for all four harnesses in `test_discovery_switch.py`; mutation-confirmed (breaking the stdio default fails the ambient eager case) |
| F2 | Major | contract + scope | R10 / 2.2 | `test_upload_tools.py:99` builds an inline `AppConfig()` server that ignores `discovery.mode`; `discovery.py:4-5` over-claims "flips every server the tests build", so the whole-suite eager run silently skips that server | fixed: `test_upload_tools_need_http` now uses `stdio_client()` (honors the mode); inline builder removed; `discovery.py` claim narrowed to "build and serve to a client" |
| F3 | Major | contract + scope | R10 / D5 | `notes.md:190` still prescribes the forbidden `MCP_TOOL_DISCOVERY=eager` env route (design-review G5 fix not propagated to this bullet) | fixed: `notes.md` R10-gate line rewritten to `pytest --tool-discovery eager` |
| F4 | Major | contract + scope | R10 | R10's "outcome recorded" is missing: unlike 2.3/3.1, no line records the eager/dynamic green runs that task 2.2 ticks | fixed: `notes.md` D5 records both green runs and the ambient guard |
| F5 | Major | contract | R8 / D5 | `test_job_inputs.py` eager branch drops the "Never ask the user for the server's token" assertion (present in `HTTP_STEPS`/detailed text, `server.py:49`) and duplicates instruction fetching instead of reusing `instructions.detailed_text` | fixed: reuses `detailed_text`; token rule asserted in both modes; dynamic keeps the bootstrap-only check |
| N1 | Nit | contract + scope | 2.1 | `notes.md:85-86` still says "the environment still runs 0.3.0"; superseded by the pin | fixed: `notes.md` D1 bullet updated to kit 0.4.0 + probe result |
| N2 | Nit | contract | D5 | `instructions.py` eager returns `name+description`, dynamic returns `str(hit)` (schema included) → non-comparable oracles | fixed: both branches return the tool description only |
| N3 | Nit | contract + scope | 2.1 | stdio initialize handshake copied a third time (`test_discovery_switch`), already drifted (`"2025-06-18"` vs `LATEST_PROTOCOL_VERSION`) | fixed: `StdioSession.initialize()` added and reused; pinned literal removed |
| N4 | Nit | contract + failure | 2.1 | subprocess env-prefix filter tuple duplicated four times | fixed: `discovery.subprocess_env()` shared; used by the three child-spawn sites |
| N5 | Nit | contract + failure + scope | 2.1 | launchers assign `sys.argv[i+1]` to `tool_discovery` bypassing the kit lowercaser, so a mixed-case typo silently reads eager | fixed: `discovery.parse_mode()` lowercases + validates; both production launchers use it |
| N6 | Nit | contract | D1 | nothing tests the `fastmcp<4.3` cap | fixed: `test_kit_adoption.py` asserts fastmcp in `[4.2.4, 4.3)` |
| N7 | Nit | contract | 2.3 | the "no cache" record has no regression guard | fixed: `test_kit_adoption.py` asserts `create_middleware() == []` |
| N8 | Nit | failure | 2.1 | `StdioSession.close` kills but doesn't `wait()` the killed child on the `wait(15)` timeout path | fixed: waits after kill |
| N9 | Nit | scope | 2.1 | `test_discovery_switch` docstring says "reaches every harness" but covers only the four helper harnesses at explicit mode | fixed: docstring rewritten to state explicit + ambient coverage |
| N10 | Nit | contract | — | `tool_discovery or discovery.mode` re-spelled in three helpers; `create_asgi_app` cleanup edge and `free_port` TOCTOU (pre-existing); `StdioSession.__init__` early-throw orphans child (near-unreachable) | accepted: near-unreachable (`__init__` orphan needs `Thread.start` failure; cleanup edge guarded by `if self.ocr`), pre-existing (`free_port` TOCTOU predates this diff), and the idiom triplication is minor |

Reviewer status: all three completed (sandbox-denied execution noted; coordinator ran the suite).
`impl_review.status: changes-requested` (F1–F5 open).

## 2026-12-11 · impl-review · phase 01 · round 2 · changes-requested

Reviewed revision: `a54c5b3` (diff base `14529a1`; HEAD `810d5b6` adds only this review markdown).
Reviewers: contract ✅ · failure ✅ · scope ✅ (policy `later_rounds` = every lens; raw reports in
`docs/reviews/2026-12-11-typed-tool-contracts/raw/impl-review-02-{contract,failure,scope}.md`).
Round-1 Majors F1–F5 and cheap Nits N1–N9 verified fixed by fresh reviewers (contract: F1–F5 hold;
failure: F2/N8, N4, N5 fixed; scope: Major 2/1 and Nits 1,2,4,5,6 fixed, no phase-02/03 over-delivery).
N10 stayed closed (accepted). Reviewers could not execute `git`/`pytest` (sandbox denies).

New round-2 findings (duplicate raises collapsed; already-decided items not reopened):

| ID | Sev | Lens(es) | Concern | Finding | Resolution |
| --- | --- | --- | --- | --- | --- |
| H1 | Major | scope | R10 / 2.2 | The four ambient cases assert `eager == (discovery.mode == "eager")`, but `discovery.mode` is the same value each harness reads as its default — a tautology that only proves "harness == global", not "global == `--tool-discovery`". The only code copying the CLI option into `discovery.mode` is `conftest.pytest_configure` (`conftest.py:26-27`); if it were silently renamed/removed/no-op, `discovery.mode` stays `dynamic`, all ambient cases pass, and `pytest --tool-discovery eager` false-greens — the exact failure R10 exists to prevent. The `test_discovery_switch.py` docstring overclaims this link. Fix suggested: assert `discovery.mode == request.config.getoption("--tool-discovery")` (non-tautological) | fixed: `test_ambient_mode_is_the_configured_option` in `tests/test_discovery_switch.py` asserts `discovery.mode == getoption("--tool-discovery")`; mutation-confirmed (neutralizing `pytest_configure` false-greens the old 4 ambient catalog cases but FAILS this one, `assert 'dynamic' == 'eager'`); docstring rewritten to name both links; suite 345 green both modes |
| nA | Nit | contract | R10 / 2.1 | `make_client` honors `discovery.mode` but has no ambient catalog assertion; a future edit dropping the mode stays green (replies are mode-invariant, so it cannot mask a schema rejection) | accepted: behavior-invariant, cannot hide an R10 rejection |
| nB | Nit | contract | 2.1 | `validator_probe_launcher.py` hand-parses `--tool-discovery` instead of reusing `discovery.parse_mode` | accepted: throwaway probe, valid lowercase literals only |
| nC | Nit | failure | 2.1 | `service_helpers.stdio_client` calls `service.initialize()` on the line before its `try`, so a throwing `initialize()` would skip `finally: cleanup()` | accepted: pre-existing pattern (mirrors `running_service`), no current caller can trigger it; not introduced by this diff |

Reviewer status: all three completed (contract passed · failure passed · scope changes-requested).
`impl_review.status: changes-requested` (H1 open; round 2 of round_limit 2 reached).

## 2026-12-11 · impl-review · phase 01 · round 3 · passed (confirm)

Round limit reached at round 2 with Major H1 open; the engineer chose "fix H1 + confirm round"
(this round, logged here with the reason per `impl-review`). Reviewed revision `2ac1d2f` (diff base
`14529a1`). Reviewer: scope ✅ only (H1 is scope-scoped; contract and failure both passed at round 2
with only accepted Nits, so the later-round lens set is narrowed to the lens that carried the open
Major). Raw report `docs/reviews/2026-12-11-typed-tool-contracts/raw/impl-review-03-scope.md`.

H1 confirmed closed: the new `test_ambient_mode_is_the_configured_option` asserts
`discovery.mode == getoption("--tool-discovery")`, whose two sides are populated independently
(pytest's option parser vs `pytest_configure`), so it catches the conftest→global break the ambient
catalog cases cannot. Coordinator separately mutation-confirmed it (neutralizing `pytest_configure`
false-greens the four old catalog cases but FAILS this one) and re-ran the whole suite green in both
modes (345 each). nA/nB/nC and round-1 N10/Nit 3 remain accepted. No phase-02/03 leakage (src/ diff
empty since round 2).

Reviewer status: passed — no Blocker or Major open, every reviewer that ran completed.
`impl_review.status: passed` (rounds 3); phase `status: impl-reviewed`.

## 2026-12-11 · impl-review · phase 02 · round 1 · changes-requested

Reviewed revision `588fde2` (diff base `48e9e2a`, frozen, tree clean). Reviewers: contract ✅
(changes-requested) · failure ✅ (passed) · scope ✅ (changes-requested). Policy: profile `small`
raised to `full` by `risk: rigorous` + triggers `public-contract`, `migration`; all three lenses
ran (round 1). Raw reports in `docs/reviews/2026-12-11-typed-tool-contracts/raw/impl-review-02-{contract,failure,scope}.md`.
Delivered: R1, R2, R3, R5, R6, R8.

| ID | Sev | Lens | Finding | Resolution |
| --- | --- | --- | --- | --- |
| M1 | Major | contract, scope | D4/R5 | `_error_result` builds the `{error}` envelope for **any** `ValueError` (`results.py:60`), so unmapped `ValueError`s get `invalid_arguments`. D4 says the mapper "catches the mapped classes" and "unmapped exceptions keep the text-only `<tool> failed (<Class>)` shape." Reachable: the upload-link cap `ValueError` (`uploads.py:99`) → `create_upload_link` reports `invalid_arguments` on a retryable capacity limit, misclassifying it as a caller fault; a pydantic `ValidationError` (server drift) would be relabeled a caller-fault code too. Fix suggested: envelope only for `ToolProblem`; everything else text-only | fixed: mapper now keys on `isinstance(exc, ToolProblem)` (`results.py:68`); bare `ValueError`/`ValidationError` are text-only, mutation-pinned by `test_an_unmapped_value_error_is_text_only`. Surfaced the upload-link cap; owner chose a 12th code `open_links_exceeded` (`uploads.py` raise, `details: {max_links}`), recorded in the D4 table and code-set test. `eb3c79c` |
| M2 | Major | contract, scope | R2 scenario 2 / task 4.3 | Every JSON reply fixture is a whole request over the inline limit → `text:null`, `next_first_page:null`; the cut JSON reply (text present + non-null `next_first_page` + `schema`) is never validated, so R2 scenario 2 is false-green. Fix suggested: add a fixture whose JSON document is cut mid-way, keeping text + `next_first_page` + `schema` | fixed: cut-JSON edge case (4 pages, `max_inline_chars=800` → stable partial) in `_edge_payloads` + `test_the_cut_json_reply_validates_with_text_and_next_page` pins non-null text/schema/`next_first_page` and validates; the prior fixtures were all whole-over-limit. `eb3c79c` |
| N1 | Nit | contract | D4/R6 | `jobs.py:21` `__all__` truncates the module's advertised API to the two re-exported error names | contested: `__all__` marks the two intentional re-exports (the classes moved to `errors.py`; the import-and-re-export is what suppresses F401), not `jobs.py`'s advertised API — its real types are imported by name, never star-imported |
| N2 | Nit | contract, scope | D3 | mapper keys on `isinstance(exc, ValueError)`, so a pydantic `ValidationError` is relabeled `invalid_arguments` | fixed: subsumed by M1 — the mapper keys on `ToolProblem`, so a `ValidationError` is now text-only, not relabeled |
| N3 | Nit | contract | R6/1.2 | expired-job reply is schema-validated in the matrix but not recorded in the `contract_fixtures` parity goldens | contested: the expired reply is schema-validated in the lifecycle matrix (4.1) in both modes; parity goldens assert dynamic-vs-eager identity of the shared success shapes, and the expired reply is mode-invariant, so it adds nothing to parity |
| N4 | Nit | failure | R4 / plan Risk | `start_ocr_job` submits + snapshots the link, then a reply-build throw returns an error with no `job_id`; a blind retry reuses `grant.snapshot` and can duplicate the job | contested: unreachable — `job_reply()` constructs the `JobReply` (`tool.py:85`) before any snapshot-affecting step, and the remaining reply-build lines only assign plain-typed attrs and `model_dump`, so they cannot raise after `start_job` closed the link; capture-job-id-pre-reply hardening not warranted |
| N5 | Nit | failure, scope | R5 / `results.py:84` | `finish`'s `assert call.result is not None` sits outside the guard, and the `ToolError` branch is now dead in production (no tool raises it) | accepted: the `assert` is the success-path invariant every tool satisfies; the raised-`ToolError` branch is defensive (mapper test asserts zero src raisers) and is exercised by the probe, so it is covered, not a defect |
| N6 | Nit | failure | R5 | no test drives a cancellation during a `wait_s` await through `tool_errors` | contested: `tool_errors` catches `Exception`, and `asyncio.CancelledError` is a `BaseException`, so a cancelled `wait_s` await propagates as cancellation rather than a coded error — the correct behavior; mapping it would be wrong |
| N7 | Nit | failure | R6 | `create_upload_link` mints the grant before the reply; a later throw leaves an orphan grant until TTL (fresh id each retry, no same-key collision) | accepted: the TTL (≤600 s) reaps the orphan grant, each retry mints a fresh id, and the reply-build that would orphan it is unreachable (see N4), so no user-visible effect |
| N8 | Nit | scope | R6 | parity fixtures don't stamp the discovery mode (reply content is mode-invariant) | contested: stamping the mode is exactly what parity must not do — the test asserts the dynamic and eager replies are identical, which requires mode-invariance; the fixtures omit the mode by design |
| N9 | Nit | scope | R3 | the kit's validator middleware skips reserved `call_tool` by its outer name (`validation.py:146`), so proxied *successes* aren't server-validated; direct-vs-proxied drift would be uncaught (reviewer couldn't fully verify inner dispatch) | contested: unproven (reviewer could not verify inner dispatch) and already covered — the contract suite validates every success reply client-side in both modes, and discovery parity (4.2) compares the dynamic-vs-eager catalogs, so reply/catalog drift is caught there |

Reviewer status: all three completed. `impl_review.status: changes-requested` (M1, M2 open; Nits
open pending the engineer's fix/contest decisions).

## 2026-12-11 · impl-review · phase 02 · round 2 · passed

Reviewed revision `14b814b` (diff base `48e9e2a`, frozen; the round-1 fixes are `eb3c79c`, the
resolutions are `b2765c2`, and `14b814b` adds the one round-2 test below). Reviewers: contract ✅
(passed) · failure ✅ (passed) · scope ✅ (passed). Policy: `impl.later_rounds` = every lens, so all
three ran again; all three had completed round 1 (contract/scope carried the open Majors). Raw
reports in `docs/reviews/2026-12-11-typed-tool-contracts/raw/impl-review-p02-r2-{contract,failure,scope}.md`.
Round-1 Majors verified fixed and complete by all three lenses (M1 mapper gates on `isinstance(exc,
ToolProblem)`, mutation-pinned; M2 cut-JSON reply generated as a real over-limit payload and validated
in both modes); the contested/accepted round-1 Nits stayed closed (reviewers brought no new evidence).
Mechanical check: `plan-tool check` 0 errors/0 warnings; all tasks ticked; every `delivers`
requirement defined with scenarios. Coordinator ran the full suite green both modes (400 each) and
`ruff`/`format`/`mypy`/`sync_agents` clean; reviewers ran their own subsets (their bash allowed
`git`/`pytest`).

Findings merged across the three lenses (duplicate raises collapsed; already-decided items not
reopened; none a Blocker or Major — Nits never lead to another round):

| ID | Sev | Lens(es) | Concern | Finding | Resolution |
| --- | --- | --- | --- | --- | --- |
| n1 | Nit | contract | 1.2 | `get_ocr_result` write and read branches duplicate the "apply `schema` + flagged lists to the model" block (`tool.py:82-86`,`103-107`) | accepted: internal duplication, no requirement breached; a helper is optional future cleanup |
| n2 | Nit | contract | R1/2.1 | `INPUT_KINDS` tuple and the `InputKind` Literal state the five values twice (`models.py:25`,`33`) | accepted: drift is caught by `test_input_kinds_are_pinned_to_the_service`; maintainability only |
| n3 | Nit | contract + scope | 3.2 | `_error_result`'s `isinstance(exc, ToolError)` branch is unreachable from a guarded body (no src `raise ToolError`); proven only on an unguarded probe | contested: defensive, probe-covered, and the same shape as the accepted N5; kept so a raised `ToolError` maps identically |
| n4 | Nit | contract | R5/R22 | path-freeness is asserted only on the unmapped branch, not on a coded error's `details` | accepted: safe by construction (every `details=` is an id or an int limit); a parametrized no-path assertion is optional hardening |
| n5 | Nit | failure | R2/4.3 | the cut-JSON reply is schema-validated but not recorded in the parity goldens (capture uses `max_inline_chars=200`) | accepted: M2's false-green core is pinned by `test_the_cut_json_reply_validates_with_text_and_next_page`; re-recording goldens is optional |
| n6 | Nit | failure | D4 | `UnknownUploadError` raises carry no `details={upload_id}` while `unknown_job` carries `details={job_id}` | accepted: the caller already holds the id; low practical cost, symmetric-data change deferred |
| n7 | Nit | failure | R5 | a write-path `OSError` (e.g. ENOSPC) is coded `invalid_arguments` (caller-arg bucket) | contested: D4's chosen taxonomy, stdio-only surface, pre-change text identical and still names the OS class; no client branches differently on it today |
| n8 | Nit | failure | R5 | the captured exception is never logged with a traceback (class name only) | contested: deliberate R22 choice (a traceback may hold a path), documented in `results.py`; debuggability trade-off is intentional |
| n9 | Nit | failure | D4/R6 | `jobs.py:21` `__all__` narrows the star-import surface | contested: re-raise of round-1 N1 (nothing star-imports; the re-export suppresses F401); no new evidence |
| n10 | Nit | failure | R5 | the documented-code-set test scans `vars(errors)`, so `InputRefused` (a `ToolProblem` in `uploads.py`) is outside it | accepted: `InputRefused` reuses `invalid_arguments`, so no drift today; scanning all subclasses later would broaden the check |
| n11 | Nit | scope | R5/4.4 | `open_links_exceeded` was the one D4 code not exercised on both the direct and proxied paths (the new code my round-1 fix added) | fixed: `test_too_many_open_links_matches_direct_and_proxied` (eager+dynamic http pair, `upload_link_max_active=1`) asserts `_code` and `wire` equality; green both modes (`14b814b`) |
| n12 | Nit | scope | R5 | `invalid_arguments` is reached via dpi/columns/format/no-input, but not the `output_path`+page-range or out-of-range triggers specifically | accepted: the code's contract (assert the code) is met by the exercised triggers; per-trigger coverage is a later addition |
| n13 | Nit | scope | R2/D3 | the read/write key-set test checks subsets + three absences, not the exact present-key set | accepted: `extra="forbid"` + subset + absence checks guard the risky cross-branch keys; an exact-set assertion is optional |
| n14 | Nit | scope | R4 | a builder-time throw after `start_job` commits would return a text-only error with no recoverable `job_id` | contested: re-raise of round-1 N4 (unreachable — post-submit lines are assignment + `model_dump`); the R4 recovery is scoped to the validator-on-success path by design |
| n15 | Nit | scope | 4.1 | fixed `/tmp/kilo/*` work dirs (not `tmp_path`) would race under parallel workers | accepted: no xdist today (serial `addopts`, one server per `with`); noted for any future parallelization |

Reviewer status: all three completed and passed; round limit (2) reached. `impl_review.status: passed`
(rounds 2); phase `status: impl-reviewed`.

## 2026-12-11 · impl-review · phase 03 · round 1 · changes-requested

Reviewed revision `2b50fe9` (diff base `61ccaed`, frozen, tree clean). Reviewers: contract ✅ ·
failure ✅ · scope ✅ (all completed). Policy: profile `small` raised to `full` by `risk: rigorous` +
triggers `public-contract`, `migration`; all three impl lenses ran (round 1). Raw reports in
`docs/reviews/2026-12-11-typed-tool-contracts/raw/impl-review-03-r1-{contract,failure,scope}.md`.
Delivered: R4, R7 (task 3.1 is the owner-only live GPU check, not a reviewer target). Coordinator's
mechanical check: `plan-tool check` 0 errors/0 warnings; delivered requirements R4/R7 both defined with
scenarios; only unticked task is owner-only 3.1.

| ID | Sev | Lens(es) | Concern | Finding | Resolution |
| --- | --- | --- | --- | --- | --- |
| M1 | Major | contract + failure + scope | R4, R7 | The example client's HTTP transport (upload-link POST + `BearerAuth` + `_make_http`) and its Docling `format=json` inline + artifact consumption (`_validate_document`, `read_resource(SCHEMA_URI)`, artifact GET, `removeprefix`) are reached by **no CI test** — only in-process/stdio with `paddle`/`text`/`http=None`. R4's "either transport" and R7's artifact path rest solely on the pending owner-only 3.1; the demo README claims CI covers "both transports". | fixed: `44d47c5` — `test_the_client_drives_a_whole_job_over_http` (real HTTP subprocess, upload-link flow, both modes) and `test_the_client_consumes_a_json_document_over_http` (new `tests.http_docling_launcher`, `format=json`, inline + stored artifact validated against the served schema, both modes); README coverage claim corrected |
| n1 | Nit | contract + failure + scope | R4/sc2 | stdio reconcile cannot observe "no blind retry": the probe id is constant and its counter lives in the subprocess, so only the in-process variant asserts `submissions()==1` | fixed: `44d47c5` — `demo_probe` gives a unique id per submission; the stdio test asserts the FIRST submission's id (`first_job_id()`), so a retry/wrong-job reconcile fails it |
| n2 | Nit | contract | 1.1 | `start_job` re-implements `call`'s mode-branch + direct/proxied call + post-error + validate sequence; the two can drift | fixed: `44d47c5` — shared `Contract._dispatch`; `call` and `start_job` both route through it |
| n3 | Nit | contract | 1.1 | `_validate_document(http, base, …)` takes `http`/`base` but never uses them | fixed: `44d47c5` — params dropped, call sites updated |
| n4 | Nit | contract | R4 | the dynamic whole-job tests never assert the fetched `outputSchema` is non-None; a dropped schema would silently skip validation inside these tests | fixed: `44d47c5` — `_assert_schema_is_load_bearing` asserts the three tools' schemas are non-null before each drive |
| n5 | Nit | contract + scope | R4 | the stdio whole-job test drops the branchable-failure (`unknown_job`) assertion the in-process twin makes | fixed: `44d47c5` — stdio drive now asserts `code == "unknown_job"` |
| n6 | Nit | contract | 2.2 | no test asserts README/ARCHITECTURE point at `tool-contracts.md`; deleting a link breaks nothing | fixed: `44d47c5` — `test_the_contracts_page_is_linked` × {README, ARCHITECTURE} |
| n7 | Nit | scope | 2.1/R7 | `UploadedFile` extends `BaseModel`, not `ReplyModel`, so `files[]` items lack `additionalProperties:false`; the page's claim was then over-broad | fixed: `44d47c5` — `UploadedFile(ReplyModel)`; the table is unchanged (fields identical), the claim is now exact |
| n8 | Nit | contract + failure | 1.1 | `make_pages.py` hardcodes a Fedora-only font path (duplicating the docling demo); a non-Fedora task-3.1 host crashes before drawing | fixed: `44d47c5` — `font_path()` with env override + multi-distro fallbacks (mirrors `make_pdfs.py`) |
| n9 | Nit | contract | 2.1 | the `generated:error-codes` "When" column is hand-typed prose (only the code set is guarded from `errors.py`) | accepted: the *code set* — the compatibility surface — is guarded; the "When" column is consumer-facing prose like the Migration section, not a schema, and is deliberately worded per code. Generating it from `cls.__doc__` would couple docs to internal class comments and collide on `invalid_arguments` (shared by `ToolProblem` and `InvalidArgumentsError`) |
| n10 | Nit | contract | 1.1 | test-support duplication: `demo_probe`/`reconcile_probe_launcher` mirror `validator_probe`/`validator_probe_launcher` scaffolding | accepted: intentional throwaway-probe pairs mirroring the phase-01 `validator_probe`+launcher convention; ~15 lines of `BaseMCPServer` boilerplate. Keeping each probe self-contained avoids coupling phase-03 test-support to a phase-01 artifact and keeps each subprocess launcher unambiguous about which probe it runs |
| n11 | Nit | failure | 1.1 | `_run` catches only `ContractError`/`LookupError`/`ValidationError`; an httpx/transport failure prints a raw traceback | fixed: `44d47c5` — `_run` catches `httpx.HTTPError`/`OSError` and reports a clean "transport or HTTP error" line |
| n12 | Nit | failure + scope | 1.1 | cosmetic: always prints "(detected)" even when `--mode` forces the mode; `--format json` on paddle is silently dropped (server would reject) | fixed: `44d47c5` — prints "forced"/"detected"; warns when `--format` is ignored for a non-Docling engine |
| n13 | Nit | failure + scope | 1.1 | the artifact GET reuses the bearer-carrying client on an unauthenticated download route; `_await_job` ignores `next_first_page` for json | accepted: the download URL is itself the shared secret, so an extra `Authorization` header on it is inert (and the CI test proves the fetch works); `_await_job` validating the first inline chunk is fine for R7 ("inline text **or** artifact"), and the whole JSON document is validated as one document in the drive |

Reviewer status: all three completed. `impl_review.status: changes-requested` (M1 open; Nits open
pending fix/contest decisions).

## 2026-12-11 · impl-review · phase 03 · round 2 · passed

Reviewed revision `6330e93` (diff base `61ccaed`, frozen, tree clean; the round-1 fixes are
`44d47c5` and the resolutions `6330e93`). Reviewers: contract ✅ (passed) · failure ✅ (passed) ·
scope ✅ (passed). Policy: `impl.later_rounds` = every lens, so all three ran again; all three had
completed round 1 (contract/scope/failure all carried the open M1). Raw reports in
`docs/reviews/2026-12-11-typed-tool-contracts/raw/impl-review-03-r2-{contract,failure,scope}.md`.
Delivered: R4, R7 (task 3.1 remains the owner-only live GPU check).

Round-1 **M1 confirmed genuinely and non-vacuously fixed** by all three lenses: the new HTTP whole-job
and Docling `format=json` inline+artifact tests run a real server subprocess in both discovery modes on
fake engines, the bearer/upload-route combination and `read_resource(SCHEMA_URI)` +
`_validate_document` against the served `document-v1.json` are CI-reached, and reviewers verified by
running the tests plus out-of-tree probes that both halves execute and fail loudly on drift (not
vacuous green). Round-1 n1–n8, n11, n12 verified fixed; n9/n10/n13 stayed accepted (no new evidence).
Coordinator ran the full suite green both modes (421 each) and `ruff`/`format`/`mypy`/`sync_agents`
clean; reviewers ran their own subsets (their bash allowed `git`/`pytest`).

Findings merged across the three lenses (duplicate raises collapsed; already-decided items not
reopened; none a Blocker or Major — Nits never lead to another round):

| ID | Sev | Lens(es) | Concern | Finding | Resolution |
| --- | --- | --- | --- | --- | --- |
| n1 | Nit | contract | R7 / M1 | `drive_job` guards the inline check behind `result.get("text") is not None` and the artifact check behind `result.get("url")`, but the Docling-JSON test asserts only `result["schema"] == SCHEMA_URI` — a later regression that clears `text` or `url` on a json HTTP reply would silently skip that validation half while the test stays green, re-opening M1 | fixed: `673b448` — the test now asserts `result.get("text") is not None` and `result.get("url")` are present (parallel to the Paddle HTTP twin's line 129), so the branches cannot be silently skipped |
| n2 | Nit | scope | R4 / sc1 | R4's "failures surface from `isError` and the code" clause is pinned over in-process and stdio (`unknown_job`) but not over HTTP — the two new HTTP tests drive only happy paths | fixed: `673b448` — the HTTP whole-job test now drives a `pytest.raises(cc.ContractError)` on `get_ocr_job` with a bogus id and asserts `code == "unknown_job"` (the failure mapper is transport-agnostic, so this completes the "either transport" claim) |
| n3 | Nit | contract | D5 | `tests/http_docling_launcher.py` duplicates the `AppConfig()`→transport/discovery/run boilerplate of `tests/http_launcher.py`, diverging only by engine + injected factory | accepted: the paddle launcher also carries the `--hang-on-page` watchdog hook, so keeping the two files unambiguous for the R28 tests is safer than folding them; ~6 config-wiring lines with no behavior at risk, and both already share `discovery.parse_mode`/`http_process` |
| n4 | Nit | contract | 1.1 | `start_job` re-extracts `error`/`code`/`details` to decide whether to reconcile, then `_raise_call` re-derives the same three on the non-reconcile path | accepted: idempotent and confined to the demo; a one-time extract reused for both the branch and the raise is optional cleanup |
| n5 | Nit | failure | R7 | `removeprefix(base)` on the artifact URL is a no-op in CI (client reaches `127.0.0.1`, store advertises `localhost`), so the intended "download from the client's own origin" relative-path branch is untested; a PUBLIC_BASE_URL the client can't reach would send the GET to an unreachable host | accepted: correct in every case the matrix covers (match and localhost-alias); the break case is a server-advertised-host problem outside this diff, and the failure is loud (`raise_for_status`/`json.loads`), never silent |
| n6 | Nit | failure | 1.1 | the example CLI (`_make_http`/`_run`) never closes its `httpx` client on any exit path; the tests close it manually | accepted: a one-shot CLI process reclaims the pool at teardown with no durable effect |

Reviewer status: all three completed and passed; round limit (2) reached. No Blocker or Major open.
`impl_review.status: passed` (rounds 2); phase `status: impl-reviewed`.

## 2026-12-11 · impl-review · phase 03 · round 3 · changes-requested

Reviewed revision `03c6006` (diff base `61ccaed`, frozen, tree clean). Reviewer: one independent,
fresh-context reviewer ✅ (completed), briefed on all five concerns at once (contract fit, scope,
failure/idempotency, AGENTS.md constraints, reuse/placement) rather than one lens. The run happened
after round 2 had passed at the round limit. Raw report:
`docs/reviews/2026-12-11-typed-tool-contracts/raw/impl-review-03-r3-independent.md`. Delivered: R4,
R7 (task 3.1 is still the owner-only live GPU check). Checks the reviewer ran: `ruff`/`format`/`mypy`
clean; `test_demo_contract_client.py` + `test_docs.py` 48 passed; full suite 421 passed in dynamic
and 421 in eager mode. The reviewer also ran `check_client.main()` against the fake-engine HTTP and
stdio launchers (CLI paths that no test exercises).

| ID | Sev | Concern | Finding | Resolution |
| --- | --- | --- | --- | --- |
| B1 | Blocker | R4 / 1.1 | `check_client.py:288-290` builds `StdioTransport(*command.split(), keep_alive=False)`, so `args`/`env` get strings and every stdio `--command`, including the default and the demo README's task-3.1 commands, fails at connect (reproduced against `tests.stdio_launcher`; `mypy --strict` flags line 290). No test calls `main()`/`_run()` and mypy covers only `scanscribe_mcp`, so CI is green and the demo README's "same code paths run in CI" is false | fixed: `c4c8267` — `shlex.split(command)` then `StdioTransport(parts[0], parts[1:], env=dict(os.environ))`; `test_the_cli_runs_a_whole_job_over_stdio` and `..._over_http` (both modes) and `test_the_cli_reports_a_client_server_mode_mismatch` call `cc.main(...)` so a broken transport fails CI; the previously-crashing stdio command was re-run by hand and exits 0 (the demo is kept out of the `mypy` target like the rest of `docs/demos`, so the tests are the guard) |
| M1 | Major | R4 / 3.1 | The demo README's eager stdio command runs the server at its dynamic default; client `--mode eager` then fails with `LookupError` (reproduced over HTTP). Exporting `MCP_TOOL_DISCOVERY` won't reach a stdio child: with `env=None` it inherits only HOME/LOGNAME/PATH/SHELL/TERM/USER | fixed: `c4c8267`+`d428edd` — `_run` now reads the server's real mode from `tools/list` and, on a client/server mismatch, prints a clear message and exits 1 (guarded by the mismatch test); the README stdio block sets `--tool-discovery eager/dynamic` in the `--command`; the stdio child gets `env=dict(os.environ)` so a `MCP_TOOL_DISCOVERY`/`SCANSCRIBE_MCP_*` export now reaches it |
| M2 | Major | AGENTS.md / R4 | `_make_http` puts the `/mcp` bearer on the httpx client used for the server-supplied `upload_url` and download `url`; in CI the host differs (`localhost` vs `127.0.0.1`) so the token goes to the server-named host every run, and a `public_base_url` on another host would receive it. Contradicts the client docstring and `tool-contracts.md:192-193,318`. Overlaps round-1 n13 / round-2 n5 (accepted); the report brings the off-host-token evidence | fixed: `c4c8267` — `_make_http` returns a plain `httpx.Client` with **no** `Authorization` header (pinned by `test_the_http_upload_download_client_carries_no_bearer_token`); the upload link and download URL are themselves the credentials and the bearer stays only on `BearerAuth`/`/mcp`; the artifact is fetched by URL **path** against the client's own origin (also closes n9); the client docstring and `tool-contracts.md:192,318` now match the code |
| n1 | Nit | R4 | the Docling/json test skips `_assert_schema_is_load_bearing`; the helper omits `create_upload_link` | fixed: `c4c8267` — the json HTTP test now calls `_assert_schema_is_load_bearing`, and the helper checks `create_upload_link` too |
| n2 | Nit | R7 | `drive_job` passes having validated no document when `text` is null and there is no `url` | fixed: `c4c8267` — `drive_job` counts the documents it validates and raises `ContractError` when a `format=json` job yields neither inline text nor an artifact |
| n3 | Nit | 1.1 | contract checks via `assert` (`:222`, `:255`) vanish under `-O` and escape `_run`'s handlers | fixed: `c4c8267` — both checks raise `ContractError` (caught by `_run`, propagated to tests) |
| n4 | Nit | reuse | `demo_probe`/`reconcile_probe_launcher` copy `validator_probe` and its launcher; the two stdio helpers in the test file differ only by module (overlaps round-1 n10, accepted) | accepted: re-raise of round-1 n10 — the probes are throwaway pairs mirroring the phase-01 `validator_probe`+launcher convention; the two stdio helpers are three-line context managers differing only by module, so folding them saves little and risks coupling phase-03 test-support to a phase-01 artifact |
| n5 | Nit | 2.1 | error-code "When" column is hand-typed and the page's JSON examples aren't validated by a test (overlaps round-1 n9, accepted) | accepted: re-raise of round-1 n9 — the *code set* (the compatibility surface) is guarded against `errors.py`; the "When" column is consumer prose. The reviewer checked the three JSON examples against the models and all pass today; auto-validating them is optional hardening |
| n6 | Nit | 1.1 | the stdio child environment whitelist is undocumented | fixed: `c4c8267` — the stdio child is now built with `env=dict(os.environ)`, which `mcp` merges over its safe default env, so `SCANSCRIBE_MCP_*`/`MCP_TOOL_DISCOVERY`/`CUDA_VISIBLE_DEVICES` reach the server; noted in the module docstring |
| n7 | Nit | scope | `UploadedFile` → `ReplyModel` tightens `check_upload`'s public schema in phase 03 with no decision-log line | fixed: `d428edd` — decision-log entry added (interface tightening, ships-in/rollback) |
| n8 | Nit | 1.1 | `command.split()` instead of `shlex.split` | fixed: `c4c8267` — `shlex.split`, folded into the B1 fix |
| n9 | Nit | R7 | `removeprefix(base)` branch is dead under the test setup (overlaps round-2 n5, accepted) | fixed: `c4c8267` — the download is built from the artifact URL's path against the client's own origin, so the branch is real and runs in CI (the artifact is fetched and validated in the json HTTP test) |

Fixes landed in `c4c8267` (client + tests) and `d428edd` (README + decision log); full suite 427
green in both modes.

Reviewer status (round 3): completed; B1 was a Blocker, so the phase could not pass on this round and
was reopened to `in-progress` pending a fix + confirmation round.

## 2026-12-11 · impl-review · phase 03 · round 4 · passed (confirm)

Confirmation of the round-3 fixes. Reviewer: one independent, fresh-context reviewer ✅ against diff
`61ccaed..1ab17eb` (fixes `c4c8267`, `d428edd`). Raw report
`docs/reviews/2026-12-11-typed-tool-contracts/raw/impl-review-03-r4-confirm.md`. Verdict: 0 Blocker,
0 Major — **approved**. All three round-3 defects confirmed genuine fixes, not false greens:

| ID | Confirmed | Evidence |
| --- | --- | --- |
| B1 | fixed, non-vacuous | transport is now `StdioTransport(shlex.split(command)[0], …[1:], env=…)`; `main()` is CI-covered; the reviewer rebuilt the broken transport in a /tmp copy and `test_the_cli_runs_a_whole_job_over_stdio` fails with the original `TypeError`, so the assertion is load-bearing; the real stdio command exits 0 |
| M1 | fixed | `_run` detects the server's real mode and exits 1 with a clear message on a client/server `--mode` mismatch (pinned by the mismatch test); README stdio commands set `--tool-discovery` in the `--command`; env reaches the child |
| M2 | fixed | `_make_http` is a plain client with no `Authorization` (pinned by a dedicated test); artifact fetched by URL path against the client origin; client docstring and `tool-contracts.md:192,318` match the code |

Residual Nits from the confirmation (neither a Blocker/Major, so no further round): **R2** (comment the
deliberate upload-vs-download asymmetry) fixed in `7e60ac6`; **R1** (round-3's "put the demo under the
repo `mypy`" sub-item) **accepted** — the demo stays out of the package mypy target by project policy
and switching the config from `packages` to `files` was judged to risk the package's static-coverage
set, so the real guard for B1 remains the CI tests (confirmed load-bearing); the two `--strict` type
errors were still removed (`_recovered_job_id` narrowing, `TextResourceContents` isinstance) in
`7e60ac6`. n4/n5 stay accepted (unchanged, re-raises of round-1 n9/n10).

Reviewer status (round 4): passed — 0 Blocker/Major, the reviewer that ran completed; suite 427 green
both modes, `ruff`/`format`/`mypy`/`sync_agents` clean.
`impl_review.status: passed` (rounds 4); phase `status: impl-reviewed`.

## 2026-12-11 · ADR review

Reviewed the ADRs in force (ADR-0001–0007, all `accepted`, none superseded) against the plan's
Decisions D1–D6. D1 is recorded in `docs/decision-log.md` (the kit/FastMCP pin); D5/D6 are tactical
(test harnesses, the docs page). **D2 + D3 + D4** — deriving every tool's `outputSchema` from a shared
`models.py` reply model and a versioned, additive-only stable error-code set returned via one mapper —
are a durable public-contract commitment that constrains every future tool and were **not** recorded in
any ADR in force. Created **ADR-0008** (typed tool contracts). No existing ADR was edited. ADR-0007
(the served JSON document schema) stays in force; ADR-0008 is complementary (the reply `outputSchema`
and error codes), not a supersede. `adr_review` set; plan `status: closed`.
