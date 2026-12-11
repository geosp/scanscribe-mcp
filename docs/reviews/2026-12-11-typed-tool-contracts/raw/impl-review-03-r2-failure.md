# Phase 03 implementation review — round 2 (failure lens)

Diff: `61ccaed..6330e93` · repo `/home/geo/develop/projects/scanscribe-mcp` · frozen commit, clean tree.
Delivers R4 + R7. Lens: what happens when the code stops partway and runs again.

## Verdict

No Blocker, no Major from the failure lens. The reconcile teeth that round 1 wanted are now genuinely
load-bearing on both transports and both modes. Two Nits, both judged acceptable/verify-limited.

## 1. `drive_job` await / side-effect ledger (the long-running unit)

Source: `docs/demos/2026-12-11-typed-contract-client/check_client.py:205-265`, reached from `_run`
(`:279-322`). Steps in order, with what is persisted on throw/death and what a next fresh run reads:

1. `files = sorted(pages.glob("*.png")); assert files` (`:221-222`). Read-only; no persist.
2. HTTP only — `link = await client.call("create_upload_link", ...)` (`:225`). Server side effect: a
   `Grant` registered in `UploadLinks` with TTL (`create_upload_link/tool.py:44`). `upload_url` is the
   store's `base_url` (`create_upload_link/tool.py:45`). Death now → orphan link, expires on TTL,
   purged. Next fresh run mints a NEW link (random `upload_id`). No id reuse.
3. HTTP only — `posted = http.post(link["upload_url"], files=...)` + `raise_for_status` (`:226-231`).
   Server effect: each file stored via `DocumentStore` part-file→`os.replace` (`documents.py:97-104`),
   so no partly-applied document is ever visible. Death mid-POST → stored files belong to that grant;
   link stays open (R29 busy flag released in `finally`, `service.py:256-257`); documents purge after
   retention. Next run: new link, new upload. Nothing to reconcile.
4. `job_id = await client.start_job(arguments)` (`:241`).
   - Server: `ocr_service.start_job` builds inputs, then inside `_admission` calls
     `self.table.submit(..., job_id=job_id)` (`ocr_service.py:403`); for an upload it then snapshots
     and closes the grant (`ocr_service.py:404-407`). `start_ocr_job/tool.py:76` runs the submit
     **before** `reply(fields)` builds the structured content (`start_ocr_job/tool.py:105`). Death now:
     the job exists and keeps running; client holds nothing → next fresh run submits a NEW job.
   - Client: on success reads `job_id`; on `output_validation_failed` recovers the created id from
     `error.details.structured_content.job_id` and does **not** resubmit (`:155-162`).
5. `status = await _await_job(client, job_id)` (`:244`, loop `:188-194`): polls
   `get_ocr_job(job_id, wait_s=30)` (≤60 times), validating every status reply. No client persist.
   Death mid-poll → orphan job (retained/purged server-side); next run starts fresh. (Accepted r1: the
   example is a stateless one-shot; no resume.)
6. `result = await client.call("get_ocr_result", {"job_id": job_id})` (`:252`). No client write;
   `drive_job` never passes `output_path`, so `write_replacing` (`ocr_service.py:1111-1121`,
   temp+`os.replace`) is not exercised on this path.
7. Docling+json only (`:254-264`): `read_resource(SCHEMA_URI)` (read), inline `text` → `_validate_document`
   (`json.loads`, no prose interpretation — R7), and over HTTP `http.get(result["url"])` →
   `_validate_document`. Death anywhere → next run re-derives; artifact stored atomically
   (`documents.py:102`), so a crash never serves a half-written document; a corrupt body would fail
   `json.loads`/`raise_for_status` and exit non-zero (correct detection, not a silent pass).

Prior-run state under the same id: impossible. `new_job_id()` = `uuid4().hex` (`jobs.py:112-113`),
upload ids / document ids are random hex; nothing is derived from run index. Cancellation: the example
never calls `cancel_ocr_job`; Ctrl-C mid-run closes the MCP session and leaves an orphan job (r1-accepted).
Two overlapping runs: independent grants + unique job ids; single server worker serializes jobs, and
`max_queued` backpressure surfaces as a `start_job` error → exit 1 (no cross-talk, no shared id).

Net: the client persists nothing, so the only failure/resume exposure is server-side durable writes
reached through it — every one is atomic (`os.replace`) and addressed by a fresh run with new ids. No
resume/idempotency defect in the unit (consistent with the r1 no-resume acceptance).

## 2. R4 no-blind-retry re-verification (round-1 changes)

Genuine teeth confirmed across both transports and both modes.

- Reconciled id == the id the tool already created: the kit wraps a schema-breaking success by
  embedding the tool's **own** payload verbatim —
  `validation.py:167` `return output_validation_error(failure, result.structured_content, result.meta)`,
  and `validation.py:99-114` puts that payload at `details.structured_content`. Because the tool built
  that payload from `job = ocr.start_job(...)` after `table.submit` (`start_ocr_job/tool.py:76`→`:105`;
  `ocr_service.py:403`), `details.structured_content.job_id` is the real, running job's id. It is not
  re-run by the middleware (`on_call_tool` calls `call_next` once, `validation.py:151`).
- Probe gives unique id per submission: `tests/demo_probe.py:54-68` increments `_submissions` then
  emits `job_id = f"{PROBE_JOB_ID}-{_submissions}"` plus a stray `injected` key. `JobReply` forbids
  extra keys (`models.py:37`, `models.py:40` → schema `additionalProperties:false`), so the payload
  always trips the kit validator (not a vacuous success).
- Detection power: a blind retry would submit again and recover `...-2`; a wrong-job reconciliation
  recovers some other id. Both transports test the FIRST id: in-process asserts
  `submissions() == 1` **and** `job_id == first_job_id()` (`tests/test_demo_contract_client.py:160-161`);
  stdio — where `submissions()` is unobservable in the child — asserts `job_id == first_job_id()`
  (`test_demo_contract_client.py:166-170`). Both parametrized eager+dynamic
  (`test_demo_contract_client.py:153,164`), so the proxy path is covered; the proxy preserves the error
  envelope because validation runs for the inner (non-reserved) tool name before `call_tool` wraps it
  (kit `RESERVED_TOOL_NAMES` skip, `discovery.py:31`; `validation.py:146`).
- Not a silent-pass: if the payload somehow did not break the schema, `Contract.start_job`'s success
  path runs `jsonschema.validate(...)` against the advertised `additionalProperties:false` schema
  (`check_client.py:164-165`), which raises `ValidationError`, so the reconcile test cannot pass
  vacuously either way.

## 3. Reused helpers read at source (cited, not assumed)

- MCP call path / dispatch (`check_client.py:111-122`): direct `tools/call` in eager, proxied
  `call_tool` in dynamic; shared by `call` and `start_job` so the mode branch cannot drift.
- Discovery proxy: kit `ExactNameSearchTransform` returns an exactly-named tool first
  (`discovery.py:38-61`); reserved names `call_tool`/`search_tools` (`discovery.py:27-31`).
- Output validator pass-through: `validation.py:99-114,117-167` (success-only, errors passthrough,
  details carries the rejected payload).
- HTTP upload link + bearer: upload URL is the store `base_url` (`create_upload_link/tool.py:45`);
  the bearer guards only `/mcp`, the upload route treats the token itself as the credential
  (`service.py:212-217`); `_make_http` attaches the bearer to the plain httpx client
  (`check_client.py:268-276`).
- Artifact download route: `/documents/{doc_id}/{filename}` GET, unauthenticated, `FileResponse`
  (`service.py:188-198`); URL built from store `base_url` (`documents.py:200-202`).
- `tests/demo_probe.py`, `tests/reconcile_probe_launcher.py`, `tests/http_docling_launcher.py`
  (Docling fake via injected `FakeDocumentEngineFactory`, `http_docling_launcher.py:30`).
- Long-poll timeout: FastMCP StreamableHTTP client defaults `httpx.Timeout(30.0, read=300.0)`
  (`fastmcp/client/transports/http.py:151-152`), so `_await_job`'s `wait_s=30` (`check_client.py:191`,
  tool caps at `le=60` — `get_ocr_job/tool.py:28`) is well inside the read timeout — no client-side
  cut-short on a slow-but-healthy job.

## Findings

### N1 — Nit — Artifact/upload URL pins to the server's advertised host, not the client's origin
Location: `check_client.py:260-264` (`path = result["url"].removeprefix(base) if base else result["url"]`),
`_make_http` base (`:268-276`); same coupling on the upload POST (`:226`, `create_upload_link/tool.py:45`).
Requirement: R7 (deterministic artifact consumption path).
Scenario: `result["url"]` is built from `store.base_url = public_base_url or http://localhost:<port>`
(`config.py:160-163`, `documents.py:201`). In the HTTP subprocess tests the client reaches `/mcp` at
`http://127.0.0.1:<port>` but the store advertises `http://localhost:<port>` (PUBLIC_BASE_URL unset),
so `removeprefix(base)` is a **no-op** and `http.get(path)` issues an absolute request to
`http://localhost:<port>/documents/...`. It succeeds only because `localhost` aliases the bound
`127.0.0.1`. The intended "download from the client's own connected origin" path (removeprefix hit →
relative path) is therefore untested. A deployment that advertises a PUBLIC_BASE_URL the client cannot
resolve while reaching `/mcp` via another reachable address sends the artifact GET to the unreachable
advertised host and fails, although the client could reach the server.
Why Nit: correct in every case the matrix covers (match and localhost-alias); the break case is a
server-advertised-host problem, not this diff's, and the failure is loud (raise_for_status /
json.loads), never a silent pass.
Exposing test: run the Docling/HTTP json test with `SCANSCRIBE_MCP_PUBLIC_BASE_URL` set to a host the
client cannot reach and assert the artifact download still uses the client's `base` (i.e. build the
download path from `result["url"]`'s path component, not `removeprefix`).

### N2 — Nit — Example CLI never closes its httpx client
Location: `_make_http` returns an `httpx.Client` (`check_client.py:268-276`); `_run` never closes it on
the success (`:321-322`) or error (`:309-320`) paths.
Requirement: none directly (R4 example quality).
Scenario: on every `_run` exit the connection pool is left open until GC/process teardown. Harmless for
the one-shot CLI (process exits). The same `_make_http`+`drive_job` pair is reused by
`test_demo_contract_client.py`, which must close it manually (`:130,:150`) — confirming the production
path leaks where the test path does not.
Why Nit: no durable effect; a one-shot process reclaims it at exit.
Exposing test: assert the client returns/uses a context manager or that `http.is_closed` after `_run`,
driven through a fake transport.

## Notes (accept / verify-limited)
- r1 n13 (bearer on the unauthenticated artifact GET; first-chunk-only json validation) and n1
  (no-resume/orphan-job of a stateless one-shot example): not re-raised; no new evidence. The orphan-job
  persistence reviewed in §1 is the same behavior r1 accepted.
- Docling artifact validation always runs (HTTP `format=json` always stores a result document; the fake
  stays under `max_inline_chars`, so both inline and artifact are checked —
  `get_ocr_result/tool.py:103-112`), so R7's artifact path is exercised, not skipped.
