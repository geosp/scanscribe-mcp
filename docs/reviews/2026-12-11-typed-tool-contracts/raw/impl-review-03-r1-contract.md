# Implementation review · phase 03 (round 1) · contract lens

Plan: docs/plans/2026-12-11-typed-tool-contracts · Phase 03 "Programmatic example, docs, live check"
Diff reviewed: `61ccaed..2b50fe9` (frozen, working tree clean, HEAD == 2b50fe9)
Delivers: R4, R7 · Tasks 1.1 (example client), 2.1 (contracts page), 2.2 (links + decision log); task 3.1 is the owner-only live run.
Checks run at this revision: `uv run pytest tests/test_demo_contract_client.py tests/test_docs.py -q` → **42 passed**.

**Verdict: no Blockers, no Majors. Phase 03 keeps its promises; 10 Nits below.**

---

## 1. Promise inventory

### R4 · Deterministic consumption without an LLM

| Promise | Enforced at | Test that fails without it |
| --- | --- | --- |
| Scenario 1: example client drives a job, every reply validates, failures surface from `isError` + code (in-process stdio, both modes) | check_client.py `Contract.call` (validate after isError-guard) + `drive_job` + `_await_job` | tests/test_demo_contract_client.py:74-85 (in-process whole job; asserts `code == "unknown_job"` on a bad id) |
| Scenario 1 on a real stdio subprocess, both modes | same client code, subprocess harness | tests/test_demo_contract_client.py:88-96 (`stdio_subprocess` via `tests.stdio_launcher`) |
| Mode detection | check_client.py `detect_mode` (search_tools presence) | both whole-job tests run both modes through it |
| Exact-name search + schema fetch from wherever the mode exposes it | check_client.py `output_schema` (tools/list eager / search_tools dynamic) | the dynamic-mode runs validate against a fetched schema; drift would fail test_contract.py's discovery-parity tests (phase 02) |
| Direct/proxied call selection | check_client.py `call` / `start_job` | same tests, both modes |
| Validation of **non-error results only** | check_client.py `call` raises before validating when `isError`; `start_job` likewise; no other reply-validation site in the diff | mutation check: moving `jsonschema.validate` above the isError branch fails the reconcile tests (the probe's rejected payload is not schema-valid) |
| Branch on `isError` + `error.code`, never text | check_client.py `ContractError`/`_raise_call`; no text block is read anywhere in check_client.py (only `structured_content`, `is_error`, outputSchema) | the `unknown_job` assertion at tests/test_demo_contract_client.py:84-85 |
| Scenario 2: `output_validation_failed` on `start_ocr_job` reconciled from `error.details.structured_content.job_id`, never blindly retried | check_client.py `start_job` + `_recovered_job_id` (exact key `structured_content` fixed by phase-01 task 3.1, notes.md "Validator behavior observed") | tests/test_demo_contract_client.py:99-108 — recovers `PROBE_JOB_ID` from the throwaway `tests/demo_probe.py` server (real `create_mcp_app`, real `JobReply` with `extra="forbid"`, stray key) and asserts `submissions() == 1`; also over stdio at :111-117 |

### R7 · Document JSON stays separate

| Promise | Enforced at | Test |
| --- | --- | --- |
| `schema` names the served resource | (behavior, pre-existing) | tests/test_contract.py:546; tests/test_json.py (SCHEMA_URI assertions incl. cut reply) |
| Inline text and artifact validate against `scanscribe://schemas/document-v1.json`, without display-text interpretation | (behavior) tests/test_json.py `validate()` incl. the cut document (pre-existing); (docs) `docs/tool-contracts.md` "Document JSON and the envelope" — inline and artifact consumption paths; (client) `drive_job` docling+json branch + `_validate_document` (json.loads + Draft202012Validator only) | docs guard: tests/test_docs.py:123-126 names the resource in the page; client path is CI-unexercised → Nit 1 |
| Docling document schema and served resource unchanged (ADR-0007) | no `src/` change in the diff | — |

### Task 2.1 / D6 · contracts page, nothing hand-typed

| Promise | Enforced at | Test |
| --- | --- | --- |
| Reply tables generated from `model_json_schema()`, fail on drift | docs/tool-contracts.md marker blocks; tests/test_docs.py `reply_table`/`_type_label`/`_region` | `test_the_reply_table_is_generated_from_the_model` × 5 models — any rename/retype/description change/hand-edit fails; marker-keyed, so swapped tables also fail; the code-set guard `test_the_error_code_table_lists_exactly_the_documented_codes` compares against `errors.ToolProblem` subclasses (src/scanscribe_mcp/errors.py:24-92) |
| Code table matches what the server emits | docs "The error codes" section | the code-set test above; per-code emission pinned by tests/test_errors.py (pre-existing) |
| No-blind-retry rule + `error.details.structured_content` + interop caveat (error-result `structuredContent` may be ignored by strict clients) | docs Errors + "`output_validation_failed`" sections | docs presence: the error-codes test; behavior behind the caveat is phase 02/kit behavior |
| Migration 0.3→0.4 + rollback | docs Migration + Rollback sections (cache no-op matches notes.md task 01/2.3) | no test (prose about process — acceptable) |

### Task 2.2 · pointers + decision log

| Promise | Enforced at | Test |
| --- | --- | --- |
| README and ARCHITECTURE point at the contracts page | README.md:5 and :116; docs/ARCHITECTURE.md:3 | **none** — no test asserts the links exist (Nit 6). I verified all links resolve manually, incl. the demo README's `../../` paths |
| Decision log records kit pin, explicit-schema mechanism, error codes, each marked with the shipping release and rollback note | docs/decision-log.md three 2026-12-11 rows, each with **Ships in:** / **Rollback:** | no test (decision log is not code); matches the plan's Rollout & rollback section |

---

## 2. Universal-claim checks

- **"validation of non-error results only"** — sites of reply validation in the diff: `Contract.call` (check_client.py) and `start_job`. Both are guarded by the isError branch first. `_validate_document` validates document JSON against the served schema, not a reply — not a violation. PASS.
- **"never by parsing text"** — searched check_client.py: the only fields read are `structured_content`, `is_error`, `outputSchema`, `name`, and resource `contents.text` (which is parsed *as JSON*, per R7's own contract, not as prose). PASS.
- **"every reply validates" (whole job)** — start (via `start_job`, validated or reconciled), each `get_ocr_job` poll (via `call`), `get_ocr_result` (via `call`), `create_upload_link` on HTTP (via `call`). All tool replies inside `drive_job` route through the validating path. PASS in the covered transports (see Nit 1 for HTTP).
- **"no blind retry" / "submits exactly once"** — no retry loop exists anywhere in check_client.py; `start_job` makes exactly one call. Observed by the submission counter on the in-process run only (Nit 3).
- **"codes are added, never removed"** — docs + decision log record the versioning rule; the code-set test fails on *any* set change, so a removal breaks the docs guard. PASS.
- **"nothing hand-typed" (tables)** — true for the five reply tables (regenerated from the models); the code table's *code set* is guarded but its "When" prose is hand-typed (Nit 5). Partial — reported.

## 3. Observability

- The reconcile probe goes through the same `create_mcp_app()` the production server uses, so the `output_validation_failed` shape and the `structured_content` key are observed live, not mocked. Good.
- The probe returns a constant `PROBE_JOB_ID`, so a *blind-retrying* client on the stdio reconcile run would still see the right id (Nit 3).
- The dynamic-mode demo tests pass even if `search_tools` entries ever stopped carrying `outputSchema` (validation would silently no-op); phase-02's parity tests would catch that regression, but the demo tests themselves don't assert the fetched schema is non-None (Nit 4).
- Drift guards observe renames, retypes, description edits, and swapped tables. They do not observe When-column prose (Nit 5) or the README/ARCHITECTURE pointers (Nit 6).

## 4. Reuse and placement

- The new fixtures reuse the right machinery: `tests/fakes.make_pages`, `tests/service_helpers.stdio_client`, `tests/discovery.subprocess_env`, `tests/stdio_launcher`, and the phase-02 `JobReply`. `demo_probe.py` deliberately reuses the real production `JobReply` for the schema-breaking payload — correct.
- Duplication found (all small, test-support only): Nits 7-8, plus make_pages/font notes (Nit 10).
- Placement matches convention: throwaway probe server + launcher pair mirrors the phase-01 `validator_probe.py` + `validator_probe_launcher.py` pair; the per-file stdio-subprocess fixture mirrors the one in `test_validator_probe.py`/`test_stdio.py` (the repo has no shared subprocess-client helper, so following that convention is fine).

---

## Findings

**Nit 1** — R4/R7 (owner-only coverage). tests/test_demo_contract_client.py:35-117 exercise the example client only over in-process and stdio-subprocess; every `drive_job` call passes `engine="paddle"`, `fmt="text"`, `http=None`. So check_client.py's HTTP branch (upload-link create + file POST + artifact GET, `_make_http`, `BearerAuth`) and its docling+json document-JSON validation (the R7 consumption path the client is meant to demonstrate) run **only** in the owner-only task 3.1. R4 scenario 1 says "either transport" (D5: "both transports"). Failure: a regression in the client's HTTP upload flow or in `_validate_document` ships silently until a GPU run. Both were observable in CI: the inline document path runs on the existing in-process docling fake (`service_helpers.stdio_client(document_factory=…, engine="docling")` with `fmt="json"`), and the artifact path on the existing HTTP launcher (`tests/http_helpers.py`). Test that would expose it: parameterize the whole-job test over the HTTP launcher, and add one docling/`fmt="json"` in-process drive.

**Nit 2** — docs/demos/2026-12-11-typed-contract-client/README.md, "What CI already covers": claims "both transports and both discovery modes" run in CI, but the enumerated runs are in-process and stdio subprocess only — the HTTP transport is not covered (see Nit 1). In this repo "both transports" has meant stdio + HTTP (plan D5). Misleads exactly the reader signing the task 3.1 record about what is already proven. Fix the sentence or add the HTTP drive.

**Nit 3** — R4 scenario 2 observability. tests/test_demo_contract_client.py:111-117 (`reconcile_stdio`) can only assert the recovered `job_id`; `demo_probe.py`'s counter lives in the subprocess and `PROBE_JOB_ID` is constant, so a client regressed to blind-retry would still pass the stdio variant (each probe call returns the same id). The in-process variant does observe it (`submissions() == 1`). Setup that would observe it on stdio: make each probe submission bump the returned id and assert the *first* id is recovered, or surface the counter through an extra probe tool.

**Nit 4** — tests/test_demo_contract_client.py:74-96: the dynamic-mode runs never assert `await contract.output_schema(name) is not None`; if search entries ever stopped carrying `outputSchema`, `Contract.call` would silently skip validation and these tests would stay green (phase-02 parity tests are the only backstop). One assert makes validation load-bearing inside these tests.

**Nit 5** — Task 2.1 "nothing hand-typed". docs/tool-contracts.md `generated:error-codes` block: only the code *set* is guarded (tests/test_docs.py:107-121 parses column 1); the "When" column is hand-typed prose duplicating the per-class docstrings in src/scanscribe_mcp/errors.py:24-92 (already divergent wording, e.g. `unknown_job`: "no job with the id (may have expired)" vs "No job has this id, or it was purged."). Editing an error docstring drifts the docs silently while `test_docs.py` stays green. The table could regenerate column 2 from `cls.__doc__` exactly as the reply tables regenerate from `model_json_schema()`.

**Nit 6** — Task 2.2 "Verify: links resolve". README.md:5/:116 and docs/ARCHITECTURE.md:3 point at docs/tool-contracts.md, but no test asserts those pointers exist; deleting a link breaks nothing. They do resolve today (verified manually, incl. the demo README's `../../` paths). Add two lines to tests/test_docs.py asserting both pages reference `tool-contracts.md`.

**Nit 7** — Self-duplication in check_client.py: `start_job` (lines ~128-160) re-implements `call`'s mode branch + direct/proxied call + post-error + schema-validate sequence (~lines 105-120). If the kit's `call_tool` envelope or the error shape changes, the two copies must both move; missing one gives a client that reconciles on one path and fails on the other. Extract the shared call-and-unpack step, keep only the reconciliation branch in `start_job`. (Task 1.1.)

**Nit 8** — Test-support duplication: tests/reconcile_probe_launcher.py:1-24 is a verbatim copy of tests/validator_probe_launcher.py:1-26 (same argv parsing, same logging setup, different import); tests/demo_probe.py duplicates the throwaway-server scaffolding of tests/validator_probe.py (BaseMCPServer subclass with identical service properties, `BaseServerConfig` factory `probe_server`/`reconcile_server` with the same signature). Failure scenario: a kit API change (e.g. `BaseServerConfig` fields) is fixed in one probe and the other probes stale behavior. `demo_probe` could extend `validator_probe` (parameterized service or a second named tool) and the launcher could take the probe module as an argument. (Task 1.1.)

**Nit 9** — check_client.py `_validate_document(http, base, schema_text, document, label)`: the `http` and `base` parameters are never used. Dead parameters invite drift (a future edit may assume auth/base handling exists there). Drop them. (Task 1.1.)

**Nit 10** — docs/demos/2026-12-11-typed-contract-client/make_pages.py:14 hardcodes the Fedora-only font path `/usr/share/fonts/liberation-serif-fonts/…`, duplicating docs/demos/2026-12-09-docling-gpu-check/make_pages.py:13; docs/demos/2026-11-22-docker-gpu-check/make_pdfs.py:46-51 already establishes a multi-distro fallback helper in this same folder family. A delegated non-Fedora runner of task 3.1 crashes before drawing any page. Mirror the `font_path()` fallback.

---

## Notes for the engineer

- The reconcile proof is genuinely strong on the in-process path: real `create_mcp_app()`, production `JobReply` with `extra="forbid"`, submission counter, both discovery modes.
- The docs drift guard is well-built (marker-keyed, order-exact, code-set from live classes); Nits 5-6 only extend it to the two unguarded parts.
- Per the review brief, task 3.1's pending owner-only GPU record is not faulted; the demo README's record section correctly refuses to record a result until the run happens.
