# Implementation review — phase 03 (lens: scope) — round 2 (confirmation)

Reviewed diff: `61ccaed3..6330e935` (frozen commit, clean tree). Round-1 diff was
`61ccaed3..2b50fe9c`; the delta since round 1 is commits `44d47c5` (M1 + nits) and `6330e93`
(records resolutions). Scope reviewed: R4 + R7, against D1–D6 and ADR-0004/ADR-0007, phase-03
Tasks 1–3. All file:line references are at commit `6330e935`.

Verdict: 0 Blocker / 0 Major / 1 Nit — **PASS** (M1 fixed; phase holds at promised scope).

Read-only confirmation. Verified by running the affected tests:
`tests/test_demo_contract_client.py` 12 passed; `tests/test_docs.py tests/test_contract.py
tests/test_json.py tests/test_demo_contract_client.py` 105 passed. The two new HTTP tests print
`uploaded N file(s) … HTTP 200`, `inline: valid document JSON` and `artifact: valid document
JSON` on both modes — confirming the new paths execute, not vacuous passes.

---

## Blocker

None.

## Major

None. Round-1 **M1** (HTTP transport and Docling `format=json` consumption untested at any
automated scope) is resolved — see "Round-2 confirmation".

## Nit

### N-A — R4's failure clause ("failures surface from `isError` and the code") is pinned over the in-process and stdio transports but not over HTTP

- **Location:** `tests/test_demo_contract_client.py:96-98` (in-process) and `:111-113` (stdio
  subprocess) assert `raised.value.code == "unknown_job"`. The new HTTP drive test
  `test_the_client_drives_a_whole_job_over_http` (`:116-131`) drives the job but never issues a
  failing call; `test_the_client_consumes_a_json_document_over_http` (`:133-161`) likewise drives
  only the happy path.
- **Requirement:** R4 scenario 1 — "drives a job on **either transport** … then every reply
  validates **and failures surface from `isError` and the code**."
- **Why it is a Nit, not a Major:** the failure path has no transport-dependent branch.
  `Contract._dispatch`/`call`/`_raise_call` (`check_client.py:111-137,180-185`) are shared by all
  transports, and the HTTP test already exercises them in both modes; the server-side envelope
  mapper in `results.py` is likewise transport-agnostic and already proven over stdio/in-process.
  Only the one HTTP call returning an error envelope is not unit-pinned. Low residual risk; a one
  line `pytest.raises(cc.ContractError)` block mirroring `:111-113` inside the HTTP test would
  close it.

---

## Round-2 confirmation

**M1's fix is genuine and non-vacuous.** Round-1 M1's named failure modes were (a) bearer/upload
interaction, (b) the `removeprefix(base)` artifact path, (c) the `read_resource(SCHEMA_URI)` +
`_validate_document` calls, none reached by CI. The fix adds real coverage:

- **HTTP whole-job (R4 "either transport"):** `test_the_client_drives_a_whole_job_over_http`
  (`:116-131`) starts a real `http_process` server in both modes, builds the bearer-auth
  `Client(f"{base}/mcp", BearerAuth(TOKEN))` plus the plain `cc._make_http` client, and drives a
  whole Paddle job through the upload-link flow — `create_upload_link` → multipart POST →
  `start_ocr_job(upload_id=…)` → result — asserting a stored download `url`. Observed
  `uploaded 2 file(s) … HTTP 200` on both modes; the bearer-vs-upload-route combination
  (bearer on `/mcp`, upload link unauthenticated) now runs in CI.
- **R7 inline AND artifact consumption at HTTP scope:**
  `test_the_client_consumes_a_json_document_over_http` (`:133-161`) runs the new
  `tests/http_docling_launcher.py` (injected `FakeDocumentEngineFactory`, so CI needs no GPU /
  PyTorch / the `docling` extra), drives a `format=json` Docling job over HTTP, and validates
  **both** the inline document and the **downloaded artifact** against the served
  `scanscribe://schemas/document-v1.json`. Observed `inline: valid document JSON` **and**
  `artifact: valid document JSON` on both modes. The `assert result["schema"] == SCHEMA_URI`
  (`check_client.py:255`) and the two `_validate_document` calls (`:259,:264`) are now CI-reached,
  not owner-only. This is exactly the test round-1 M1 said was missing.
- The demo README's "What CI already covers" (`docs/demos/2026-12-11-typed-contract-client/README.md:44-50`)
  now states the real HTTP server, the Docling `format=json` artifact validation and the
  reconciliation are covered, and that CI cannot run the real engines — accurate against these
  tests.

**Round-1 nits re-checked for scope fidelity (the brief says confirm genuine, not vacuous, coverage):**

- **N1 (no-blind-retry over stdio had no teeth):** fixed genuinely. The probe now stamps a
  unique job id per submission (`tests/demo_probe.py:55-63`, `job_id = f"{PROBE_JOB_ID}-{_submissions}"`),
  and the stdio test asserts `job_id == first_job_id()` (`test_demo_contract_client.py:170`). A
  blind retry would submit a second job and reconcile the later id, so it now fails. Observed
  `reconciled job …-0123456789-1`. The in-process twin keeps `submissions() == 1`
  (`:161`).
- **N4 (validation could be vacuous if the advertised schema were None):** fixed genuinely.
  `_assert_schema_is_load_bearing` (`:79-83`) asserts a non-null `outputSchema` for
  `start_ocr_job`/`get_ocr_job`/`get_ocr_result` before every drive (`:91,:107,:124`), closing the
  `if schema is not None: validate(...)` vacuity in `check_client.py:135-136`.
- **N2 (dead `_validate_document` params), N5 (`--format` silently ignored on Paddle), N6
  (stdio twin dropped the failure assert), N7 (bearer header on the unauthenticated download
  route),** and the `_dispatch` refactor: all addressed in `check_client.py`. N7 is now exercised
  benignly by the HTTP artifact download (`http.get` on the download route carries the bearer
  header; the route ignores it — download succeeded). N3 (UploadedFile item schema):
  `UploadedFile` now extends `ReplyModel` (`models.py:168`) so `files[]` items declare
  `additionalProperties:false`; this is safe because `check_upload` constructs items with exactly
  `{id, filename, size}` (`features/check_upload/tool.py:62-64`), and the item schema is
  load-bearing — `tests/test_contract.py:456-464` validates a `check_upload` reply whose `files`
  holds two items. The docs' "declares `additionalProperties: false`" claim is now uniformly true.

**Round-1 accepted items (n9 detection assertion, n10 README wording, n13 decision-log wording)**
were not re-examined and are not re-raised (per the brief); no new evidence contradicts their
acceptance.

**Mechanisms the brief names as scope candidates, re-checked:** the reconcile probe's per-submission
counter (`demo_probe.py`, above) and the polling budget in `_await_job`
(`check_client.py:188-194`, `max_waits=60 × wait_s=30`) are consistent with the promised scope — the
budget is a demo-only ceiling and the fake engine finishes on the first poll, so no CI run
approaches it. No lock/cache/window/checkpoint in the diff is created, reset or checked at a
different scope than promised; the server's bearer-token, hidden-tool, upload-link and size/page
boundaries (R8) are untouched by this diff and the contract matrix still passes.

**Conclusion:** the phase now holds at the scope R4 and R7 promise — both transports, both
discovery modes, and the R7 inline-plus-artifact document path are exercised in CI on fake
engines, and the no-blind-retry and schema-load-bearing properties have real teeth. The single
residual item (N-A) is a low-risk coverage gap on R4's failure clause over HTTP only, mitigated by
shared transport-agnostic code, and is not a reason to withhold this phase.
