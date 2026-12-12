# Implementation review · Phase 03 (typed-tool-contracts) — FAILURE lens — round 1

Diff reviewed (frozen, clean tree):
`git -C …/scanscribe-mcp diff 61ccaed3..2b50fe9c`
Delivers R4, R7. Lens: what happens when the code stops partway and runs again.

Reviewer ran read-only checks only. Observed live: `tests/test_demo_contract_client.py` → 8 passed;
`tests/test_docs.py` → 34 passed; `ruff check`/`ruff format --check` on the new files → clean.

## Scope note on "long-running units"

The only long-running unit this diff adds is the example client
`docs/demos/2026-12-11-typed-contract-client/check_client.py`. It is a **stateless, one-shot
program**: it holds no store, writes no file, generates a fresh server-side id every call, and has
no resume logic. The server-side worker it drives (`ocr_service._work`/`_run`) is **unchanged by
this diff** and is reviewed only as the behavior the client reads. `make_pages.py` (one-shot PIL
write) and `tests/reconcile_probe_launcher.py` / `tests/demo_probe.py` (test servers) have no
multi-step lifecycle. So the classic "resume reads what the last run left" surface is almost entirely
server-side and is never re-read by the client — see Findings 1 and 3.

## Ordered awaits / side effects in `drive_job` (the main unit)

HTTP path (`drive_job`, check_client.py:206):
1. `client.call("create_upload_link", …)` → server side effect: an upload Grant/link with a TTL is
   created (a persisted side effect that outlives the client). [check_client.py:224-226]
2. `http.post(link["upload_url"], files=…)`; `posted.raise_for_status()` → server stores the page
   documents and associates them to the link. [check_client.py:227-232]
3. `client.start_job(arguments)` → the reconciling path (see below). On the real server,
   `ocr_service.start_job` `table.submit`s the job at **ocr_service.py:403 (inside the admission
   lock)**, *before* the tool builds its reply, then `results.reply` produces structured content and
   the FastMCP middleware stack runs.
4. `_await_job` → repeated `get_ocr_job(wait_s=30)` (≤ `le=60`, ok — get_ocr_job/tool.py:24-31);
   read-only, each reply validated. [check_client.py:187-194, 244]
5. `client.call("get_ocr_result", {job_id})` → read; on HTTP the reply carries `url` for the
   artifact. [check_client.py:251]
6. json branch (docling+json only): `assert result["schema"]==SCHEMA_URI`,
   `(contents,) = await client.client.read_resource(SCHEMA_URI)`, `_validate_document` on inline
   `result["text"]`, then `http.get(url.removeprefix(base))` + `raise_for_status()` + validate the
   artifact bytes. [check_client.py:253-263]

stdio path skips 1-2 and passes `input_path`; it never enters the json/artifact branch in the
whole-job tests (they call with `http=None`).

For each step, "if it throws / the process dies here":
- **Before any first save (step 3, pre-submit)**: nothing persisted; a fresh run is clean. ✓
- **After last save, before completion (dies at step 4/5/6)**: the job is already `submit`ted and is
  running or finished server-side as an **orphan** (nothing follows it); a fresh run starts a *new*
  job + *new* upload link and never reads the orphan. The stored result/links age out via the purge
  timer and upload TTL. No id is reused. ✓ for R4 (which is about the in-call `output_validation_failed`),
  accepted for a stateless example — see Finding 3.
- **Partly-applied write**: the client writes nothing; server result save (`write_replacing`,
  ocr_service.py:1111) is a temp-file + `os.replace`, but it is **not in this diff** and the client
  never uses `output_path`. N/A to this diff.
- **Prior run left state under the same key/id**: every id is fresh (`new_job_id`/`secrets`), so no
  key collision across runs. ✓
- **Cancellation while paused/waiting (step 4, a `wait_s=30` server wait)**: Ctrl-C raises
  `CancelledError`; the client exits, the server job keeps running (orphan). No resume. Same as above.
- **Two runs overlapping**: jobs queue behind the single worker; `_await_job` allows ~60×30 s, so a
  queue delay is tolerated, no corruption. ✓
- **Upload-post death (between 2 and 3)**: stored docs under a now-orphaned link expire; fresh run
  re-uploads under a new link. No reuse. ✓

## R4 · no-blind-retry — verified satisfied (no finding)

- The client calls `start_ocr_job` **exactly once** per `drive_job` (no retry wrapper, no loop).
- On `is_error`, `start_job` (check_client.py:133-163) only reconciles when
  `code == "output_validation_failed"` **and** `details.structured_content.job_id` is a `str`
  (`_recovered_job_id`, check_client.py:171-177); every other failure is raised unchanged. It does
  not resubmit.
- **The reconciled id is the id the tool already created**: `ocr_service.start_job` submits the job
  (ocr_service.py:403) before the tool builds its reply; on a schema break the kit's
  `OutputValidationMiddleware` replaces the *success* but preserves the payload
  (`validation.py:99-114`: `details.structured_content` = the tool's `structured_content`, whose
  `job_id` = `job.id`). A *coded* tool error is already `is_error` and is passed through untouched
  (`validation.py:159-160`), so it never carries `details.structured_content.job_id` and can't be
  mis-reconciled to a phantom job.
- Dynamic/proxied mode: the proxy is FastMCP `call_tool`
  (`fastmcp/server/transforms/search/base.py:386` → `await ctx.fastmcp.call_tool(name, arguments)`),
  which re-enters the middleware for the inner typed tool, so `output_validation_failed` surfaces
  through the proxy and the inner result's `structuredContent` is returned unwrapped — validated by
  the passing in-process **and** stdio **dynamic** reconcile tests.
- CI guard is real: `test_the_client_reconciles_a_validation_failure_in_process` asserts
  `submissions() == 1` (tests/test_demo_contract_client.py:107); a code path that resubmitted would
  make that fail.

---

## Findings

### Major

**M1 — R7 / R4 json-artifact consumption path has zero CI coverage; demo README overstates coverage.**
- Location: `check_client.py:253-263` (json/artifact branch) + `206-263` (HTTP `drive_job`);
  `tests/test_demo_contract_client.py:81,96`.
- Requirement: **R7** ("Given a succeeded `format=json` job … `schema` names the resource and the
  inline text or artifact URL parse without display-text interpretation"); R4's whole-job claim.
- Scenario: the only two whole-job tests call `drive_job(..., fmt="text", engine="paddle")` with
  `http=None`. The `engine=="docling" and fmt=="json"` branch — `assert result["schema"]==SCHEMA_URI`,
  the `(contents,) = read_resource(SCHEMA_URI)` one-tuple unpack, the `url.removeprefix(base)` +
  `http.get` artifact fetch, and `_validate_document` against the served `document-v1.json` — is
  never executed in CI, on any engine, in either mode, over any transport. Neither is the HTTP
  upload path (`create_upload_link` + `http.post`). If the artifact URL is mis-resolved, the
  resource returns more than one content block, a docling fake reply gains a stray key, or the
  artifact route changes, CI stays green; only the **unchecked** task 3.1 GPU check (`[ ] 3.1`)
  would ever notice. This is exactly the stop-partway/parse path the failure lens targets.
- Evidence: tests call `drive_job` only with `paddle/text`, `http=None`; README
  "What CI already covers" states "The same code paths run in CI … both transports and both discovery
  modes", which is true for paddle/text but **not** for the HTTP-upload + docling/json/artifact path it
  advertises in "Run it".
- Exposing test: parameterize a docling whole-job drive over the HTTP harness
  (`tests/http_helpers` + a `service_helpers.docling(...)` fake-engine server + a bearer), calling
  `drive_job(..., engine="docling", fmt="json", http=client, base=url_base)`, asserting the inline
  reply and the downloaded artifact both validate, and that the upload `http.post` reaches 2xx. The
  harnesses already exist, so this is writable now.

### Nits (one line each)

- **N1 — Reconcile→follow-job never exercised end-to-end.** `check_client.py:154-162` returns the
  recovered id and CI asserts it, but the probe's id is a constant, not a live job, so no test polls
  or fetches result for a *recovered* id (tests/test_demo_contract_client.py:104-117); a break in the
  reconcile→`_await_job` chain against a real created job is uncovered (hard to build since D3 makes
  the real break rare — acceptable, noted).
- **N2 — No resume; orphan jobs on death.** The client persists nothing and never reads a prior run's
  server state, so any death after `start_job` (or after the upload) leaves a running job / link that
  only TTL/purge clears, and the next run starts a fresh job (check_client.py:206-252). Correct for
  R4 and fine per D5's "example" scope; flagged because the brief asked about run-again behavior.
- **N3 — `_run` swallows only `ContractError`/`LookupError`/`ValidationError`.** httpx errors from the
  upload `post`/artifact `get` (`raise_for_status`, connection refused) and fastmcp transport errors are
  uncaught → raw traceback + non-zero exit instead of the "contract check failed / branchable code"
  line (check_client.py:309-313,232,262); contradicts the docstring's "Exits non-zero if any reply
  breaks its advertised schema or a job does not succeed" for non-tool failures.
- **N4 — "(detected)" printed even when `--mode` forces it.** `contract.dynamic` is set from
  `--mode`, then `detect_mode()` returns the cached value, yet the log always prints "(detected)"
  (check_client.py:295-298). Cosmetic mislabel on a forced run.
- **N5 — Dead parameters in `_validate_document`.** `http` and `base` are accepted but unused
  (check_client.py:196-204); ruff does not flag unused *args*, and the demo is outside mypy
  (`pyproject` `[tool.mypy] packages=["scanscribe_mcp"]`), so the demos are lint-gated but not
  type-gated — dead/loose demo code slips.
- **N6 — `--mode eager` against a dynamic server yields a confusing error.** Forcing eager makes
  `output_schema` read `tools/list`, which has only the reserved tools → `LookupError("tools/list has
  no tool named …")` rather than a "mode mismatch" message (check_client.py:100-112); acceptable for an
  explicit override, noted as a mismatch.
- **N7 — Submit-once guarded in-process only.** `test_..._over_stdio` recovers the id but neither
  resets nor asserts `submissions()` (subprocess has its own counter), so "never submits twice" is
  asserted only by the in-process case (tests/test_demo_contract_client.py:104-117); low risk since
  the client path is transport-independent.
- **N8 — `make_pages.py` hard-codes a font path.** `FONT = "/usr/share/fonts/liberation-serif-fonts/
  LiberationSerif-Regular.ttf"` (make_pages.py:12) raises if absent, blocking the documented manual/GPU
  path; CI is unaffected (client tests use `tests.fakes.make_pages`, solid PIL images), so this only
  bites the task 3.1 run host.
- **N9 — Reconcile trusts `details.structured_content.job_id` without confirming the job exists**
  (check_client.py:171-177). Correct here (verified: submit precedes reply at ocr_service.py:403 and
  the payload is preserved by validation.py:99-114), so no defect — recorded so the assumption is not
  lost.
- **N10 — `_await_job` ignores `next_first_page` for json** and validates only the first inline chunk,
  then the artifact (check_client.py:258-259). Fine for R7 ("inline text **or** artifact"), noted for
  completeness.

## Bottom line
R4's no-blind-retry rule is correctly implemented and the reconciled id is verifiably the id the tool
already created (both transports, both modes), with a real submit-once CI guard. The main risk is M1:
R7's json/artifact consumption — the code path most likely to hold a latent wrong-URL /
wrong-unpack / stray-key failure — is exercised only by the not-yet-performed GPU check, and the demo
README overstates what CI covers.
