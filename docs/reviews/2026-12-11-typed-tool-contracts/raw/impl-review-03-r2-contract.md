# Implementation review · phase 03 · round 2 (confirmation) · contract lens

Reviewed revision: `6330e93` (diff base `61ccaed`, frozen, working tree clean — confirmed
`git status` empty, HEAD == `6330e935bfbbde63335762d3bfb4e04e0654bb56`).
Delivered requirements: **R4** (deterministic consumption without an LLM), **R7** (document JSON
stays separate). Reviewer executed `git`/`pytest`/`ruff` (allowed here) plus an out-of-tree probe.

Round-1 outcome reviewed: contract/scope carried the open **Major M1** (HTTP transport + Docling
`format=json` inline+artifact consumption were CI-uncovered). This is the round-1 M1-confirmation
round; the contract lens re-ran because M1's contract claim ("R4 either transport", "R7 inline +
artifact") is what the fix targets. Already-decided items n9, n10, n13 are not reopened.

## Verdict

**M1 is genuinely and non-vacuously fixed.** The contract is kept for R4 and R7. No Blocker, no
Major, one new **Nit** (M1-coverage mutation-robustness), one cosmetic one-line nit in the demo.
Round-1 fixes n1–n8, n11, n12 all verified present and load-bearing. Recommend `passed`.

## 1. Promises — each delivered requirement, scenario, and decision-as-rule

| Promise | Enforcing code (file:line) | Test that fails without it |
| --- | --- | --- |
| R4 ·1 client drives a job on **either transport**, every reply validates | `check_client.py:124-137` (`call` validates every non-error `structuredContent`), `205-265` (`drive_job`) | `test_demo_contract_client.py:86/102/117` (in-process, stdio subprocess, HTTP subprocess) — remove validation in `call` → `jsonschema` ValidationError propagates, test errors |
| R4 ·1 failures surface from `isError`+code, never by parsing text | `check_client.py:124-137,180-185` (`_raise_call` reads `structuredContent.error.code`) | `test_demo_contract_client.py:96-98,111-113` assert `ContractError.code == "unknown_job"`; text-parsing would not yield the code |
| R4 ·1 every **non-error** result validated only | `check_client.py:133` (`if result.is_error: raise` before line 136 validate) | recipe correctness; the reconciliation test (`:154-161`) only passes because an error result is *not* validated against the success schema |
| R4 ·2 `start_ocr_job` `output_validation_failed` reconciled from `error.details.structured_content`, no blind retry | `check_client.py:139-169` (`start_job`), `172-177` (`_recovered_job_id` reads `details["structured_content"]["job_id"]`) | `test_demo_contract_client.py:154-161` (in-process: `submissions()==1` + `job_id==first_job_id()`) and `:164-170` (stdio: recovered id == first submission's). A retry bumps the probe counter → `"-2"` id and `submissions()==2` → both asserts fail. A wrong recovery key (not `structured_content`) → `_recovered_job_id`→None → `_raise_call` → ContractError, test errors |
| R7 a succeeded `format=json` job: `schema` names the resource; inline text **or** artifact parse, no display-text interpretation | `check_client.py:254-265` (assert `schema==SCHEMA_URI`, `read_resource(SCHEMA_URI)`, `_validate_document` on inline and artifact), `197-202` (`_validate_document` = `json.loads`+`Draft202012Validator`, no prose) | `test_demo_contract_client.py:133-150` (both modes). Empirically confirmed both halves run (see §3). Serve a non-conforming document / corrupt the schema / remove `read_resource` / break `/documents` → ValidationError / McpError / `raise_for_status`, test errors |
| R7 docs give the deterministic consumption path for inline **and** artifact | `docs/tool-contracts.md:297-320` (envelope-vs-document split; inline `json.loads(result["text"])` vs artifact `GET url`, both validated against the **served** schema) | `test_docs.py:123-125` (`test_the_contracts_page_links_the_served_document_schema`); the inline+artifact prose itself is a docs artifact not unit-asserted (acceptable — prose) |
| R4 example uses `--mode`/`--transport` flags, live URL or stdio command | `check_client.py:325-337` (`main` argparse) | CLI exercised indirectly; the CI harness drives `Contract`/`drive_job` directly. Not a contract breach (D5 covers CLI reachability separately) |
| D5 (rule) contract tests reuse the existing harnesses, both modes, both transports | reuses `service_helpers.stdio_client`, `tests.stdio_launcher`, `tests.http_launcher`, `http_process(module=…)` + `discovery.subprocess_env/parse_mode` | the 12-test matrix itself; a new bespoke harness would be a D5 miss (none seen) |
| D6 (rule) one contracts page, tables generated from the models, drift-guarded | `docs/tool-contracts.md` generated markers; `test_docs.py:60-103,96-103` | `test_the_reply_table_is_generated_from_the_model` — hand-edit a table or retype a field → drift assert fails |
| Decision-as-rule: the code set in docs equals the emitted codes | `docs/tool-contracts.md:253-268`; `test_docs.py:106-120` (`codes == defined` over `errors.ToolProblem` subclasses) | add/remove/drop a code → set-difference assert fails |

No promise in R4/R7 lacked both enforcing code and a failing test.

## 2. Universal claims checked one by one

- R4 "**never** by parsing text" — applies to every client read of a result: `call` (136), `start_job`
  (165), `_recovered_job_id` (174), `_await_job` (191 via `call`), `_validate_document` (199-201,
  `json.loads` of the document, not prose). ✅ No `str` parsing of any result body.
- R4 "**every** reply validates" — in `drive_job`: `create_upload_link` (`call`), `start_job`
  (`call`+validate or reconcile), each `get_ocr_job` status (`_await_job`→`call`), `get_ocr_result`
  (`call`). ✅ each goes through the validating path.
- R4 `start_job` "keeps following the job; **never** submits again" — enforced by control flow: the
  recovery branch `return job_id` before any re-dispatch (`check_client.py:155-162`), single
  `_dispatch` at `:150`. ✅ structurally one submit per call.
- Docs "**added, never removed**, none parsed from text" (`tool-contracts.md:250`) — guarded as the
  code **set** by `test_docs.py:106-120`; the per-code "When" column is prose (accepted n9). ✅
- Docs `additionalProperties:false` "a reply that grows a field the model never had fails"
  (`tool-contracts.md:32-33`) — verified `JobReply.model_json_schema().additionalProperties is False`
  (ran it); the reconciliation probe relies on exactly this (`demo_probe.py:60-68` stray `injected`
  key). ✅
- R7 "the document JSON stays governed by the served resource" (ADR-0007) — served only on Docling
  servers (`service.py:165-166`, `_register_schema`); reply `schema` field set only on json jobs
  (`get_ocr_result/tool.py:39-43`). ✅

## 3. Observability — M1 fix verification (the round-1 Major)

I confirmed the fix is genuine, non-vacuous coverage that executes the real HTTP transport and the
Docling `format=json` inline+artifact consumption, by running:

- `uv run pytest tests/test_demo_contract_client.py -q` → **12 passed** (6 tests × {eager,dynamic}).
- An out-of-tree probe (read-only; script in `/tmp/kilo`, not the repo) that mirrors
  `test_the_client_consumes_a_json_document_over_http` exactly and prints what ran. Output:
  `uploaded 3 file(s) through the link: HTTP 200` · `inline: valid document JSON` ·
  `artifact: valid document JSON` · `schema=scanscribe://schemas/document-v1.json
  inline_text_present=True url_present=True` in **both** eager and dynamic.

Per M1 sub-claim:

- **upload-link POST** — `check_client.py:226-231`; probe prints HTTP 200; `raise_for_status` means a
  broken upload endpoint or wrong `upload_id` fails the test (the test does not catch httpx errors).
- **bearer-auth client** — `test_demo_contract_client.py:122,142` `BearerAuth(TOKEN)`; the subprocess
  enforces bearer because `create_auth_provider` returns a verifier whenever a token is set
  (`server.py:145-148`, token comes from the subprocess env). A wrong/missing token → 401 on the
  first `list_tools()` inside `drive_job`→`detect_mode`, so the bearer path is load-bearing. (The
  upload/download `httpx` client sends no bearer in CI because `conftest.py:31-35` deletes
  `SCANSCRIBE_MCP_*`; that is the unauthenticated route per accepted n13 — not a gap.)
- **artifact `http.get`** — `check_client.py:260-264`; probe ran it and validated the bytes;
  `raise_for_status` catches a broken `/documents/{id}/{filename}` route.
- **`read_resource(SCHEMA_URI)`** — `check_client.py:256`; resource registered only on Docling servers
  (`service.py:165-186`), so removing `_register_schema` makes this raise.
- **`_validate_document` against the served document-v1.json** — `check_client.py:197-202`; I read
  `schemas/document-v1.json` and it is a strict 2020-12 schema (`additionalProperties:false` at every
  level, `required:[schema_version,engine,model_revision,pages]`, `const:1`, block enum). It is the
  only guard that the *produced document JSON* conforms (the server-side kit validator checks the
  `OcrResultReply` `structuredContent`, never the inner document), so this is the real R7 conformance
  check. A schema/document drift raises `ValidationError`.
- **reconciliation** — `JobReply` is `extra="forbid"` (verified `additionalProperties:False`), so the
  probe's stray key guarantees the kit's `OutputValidationMiddleware` replaces the success with
  `output_validation_failed` carrying `details.structured_content`. The in-process test's
  `submissions()==1` empirically proves no blind retry; the stdio test's `job_id==first_job_id()`
  proves the recovered id is the first submission's (the probe mints a unique id per submit —
  n1 fix). Non-vacuous.

## 4. Reuse and placement

Diff-added symbols, checked for missed reuse / self-duplication:

- `check_client.py` (`Contract`, `_dispatch`, `call`, `start_job`, `_recovered_job_id`, `_raise_call`,
  `_await_job`, `_validate_document`, `drive_job`, `_make_http`, `_run`, `main`) — standalone demo by
  design (D5: mirrors kit `contract_client.py`). n2 already factored `call`/`start_job` onto shared
  `_dispatch`. Residual: `start_job` (152-154) re-extracts `error/code/details`, then `_raise_call`
  (182-184) re-extracts them — see Nit N2.
- `tests/demo_probe.py`, `tests/reconcile_probe_launcher.py` — throwaway probe pair mirroring the
  phase-01 `validator_probe` convention; accepted n10, not reopened.
- `tests/http_docling_launcher.py` — near-duplicate of `tests/http_launcher.py` (both read env, set
  transport/tool_discovery, run); differs only by `engine="docling"` + injecting
  `FakeDocumentEngineFactory` and dropping the `--hang-on-page` hook. A single `--engine`-flagged
  launcher would remove the boilerplate, but touching the watchdog launcher is riskier than the
  ~6 duplicated lines; placement (a subprocess needs the extra factory) is correct. Nit N1.
- `http_helpers.http_process` gained `module=` — good extension of an existing helper (not a new one);
  the `--tool-discovery` default + `discovery.subprocess_env()` are reused. ✅
- `test_docs.py` — `reply_table`/`_region` reuse `model_json_schema()`; `UploadedFile` added to
  `TABLE_MODELS`. n7 fix (`UploadedFile(ReplyModel)`) verified in `models.py:168`.

## Findings

### M1 fix — confirmed
Genuine, non-vacuous, both halves execute in both modes (§3). No finding.

### N1 — Nit · `tests/http_docling_launcher.py` vs `tests/http_launcher.py` (reuse, D5)
The two subprocess launchers duplicate the same `AppConfig()`→transport/tool_discovery/run
boilerplate; they diverge only in engine selection and the injected factory. A `--engine` flag on the
existing paddle launcher would reuse it. Not raised before (not in round-1 lists). Judged acceptable:
the paddle launcher also carries the `--hang-on-page` watchdog hook, so a separate file keeps that
launcher unambiguous for the R28 tests; the duplication is ~6 lines of config wiring with no behavior
at risk. Failure scenario for keeping as-is: a future env-handling fix lands in one launcher and not
the other (mitigated — both already share `discovery.parse_mode` and `http_process`).

### N2 — Nit · `check_client.py:152-154,180-185` (cosmetic self-duplication)
`start_job` extracts `error`/`code`/`details` inline to decide whether to reconcile, then on the
non-`output_validation_failed` path calls `_raise_call`, which re-derives the same three values from
`result.structured_content`. Harmless (idempotent) and confined to the demo. Acceptable; a one-time
extract reused for both the branch and the raise would remove it.

### N3 — Nit · `check_client.py:258-264` + `test_demo_contract_client.py:149` (M1-coverage mutation-robustness)
`drive_job` guards the inline check behind `if result.get("text") is not None` and the artifact check
behind `if http is not None and result.get("url")`, and the Docling-JSON test asserts only
`result["schema"] == SCHEMA_URI` — it does not assert `text`/`url` are present. Both fields are
present today (probe-verified), so both branches run; but a regression that clears `url` (or `text`)
on a Docling `format=json` HTTP reply would silently skip that half of the artifact/inline validation
while the test stays green — re-opening the M1 gap the fix closed. The Paddle HTTP twin already
guards this with `assert result.get("url")` (`test_demo_contract_client.py:129`).
Failure scenario: a later edit to `get_ocr_result` drops the `document`/`url` assignment on the json
branch (`get_ocr_result/tool.py:110-112`) → `drive_job` skips the artifact GET and its validation →
`test_the_client_consumes_a_json_document_over_http` still passes → CI no longer guards the R7
artifact path. Fix: add `assert result.get("url")` and `assert result.get("text") is not None` (or an
`assert result.get("url") or result.get("text")` plus a "both" check) to that test, parallel to
line 129. Not observable by any current assert (this is exactly the observability gap the finding
names); evidence: guard at `check_client.py:260`, missing assertion at `test_demo_contract_client.py:149`.

## Notes (not findings)
- Task 3.1 (owner GPU live check) is correctly left unticked; the demo README
  (`docs/demos/2026-12-11-typed-contract-client/README.md:52-63`) carries the "pending" record scaffold
  and does not claim a signed run — no false completion. R9's CPU-on-fakes scenario is satisfied by the
  engine-free CI matrix.
- Task 2.2 satisfied: README (`README.md:5,115`) and `docs/ARCHITECTURE.md:3` link the contracts page
  (`test_the_contracts_page_is_linked` guards it), and the three `docs/decision-log.md` entries each
  carry "**Ships in:**" + "**Rollback:**" markers so a rollback can annotate them.
- `ruff check` clean on all new files.
