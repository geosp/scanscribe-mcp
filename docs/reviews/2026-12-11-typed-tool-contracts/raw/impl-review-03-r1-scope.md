# Implementation review — phase 03 (lens: scope) — round 1

Reviewed diff: `61ccaed3..2b50fe9c` (frozen commit, clean tree).
Scope reviewed: R4 + R7, against Decisions D1–D6 and ADR-0004/ADR-0007, and phase-03 Tasks 1–3.
All file:line references are at commit `2b50fe9c`.

Overall: the happy-path lifecycle, the in-process reconciliation with a submission counter, the
generated reply tables, the error-code drift guard and the R7 document-JSON behavior (in
`tests/test_json.py`) are correct and tested. The scope problems are concentrated in the new
example client `check_client.py`: its HTTP transport and its `format=json` document/artifact
consumption are implemented but exercised by **no automated test**, so R4's "either transport"
promise and the R7 artifact path rest entirely on the pending owner-only GPU record (task 3.1).

---

## Major

### M1 — `check_client.py`'s HTTP transport and docling/`format=json` consumption are untested at any automated scope (R4, R7)

**Location:** `docs/demos/2026-12-11-typed-contract-client/check_client.py` — `_run` HTTP branch
(`StreamableHttpTransport`/`BearerAuth`, lines ~316-321), `_make_http`, the upload-link POST and
artifact `http.get` in `drive_job` (lines ~200-235), the `if engine == "docling" and fmt == "json"`
block (`assert result.get("schema") == SCHEMA_URI`, `read_resource(SCHEMA_URI)`, `_validate_document`
inline, artifact download+validate).
**Requirement/Decision:** R4 scenario 1 ("drives a job on either transport in either mode"); R7
(the artifact consumption path).
**What is tested:** the only two CI drivers of `check_client.py` are
`tests/test_demo_contract_client.py:76` and `:90`, and both call
`cc.drive_job(..., fmt="text", engine="paddle")` with `http=None` — i.e. an in-process or stdio MCP
client and the stdio `input_path` branch. The upload-link POST, the bearer-auth HTTP client, the
artifact GET and the whole docling/JSON branch (`_validate_document`, `read_resource(SCHEMA_URI)`,
`assert result.get("schema")`) are reached only by `_run`'s `--transport http` entry, which no test
invokes. `tests/test_demo_contract_client.py` never imports or references `http_process`.
**Failure scenario (inputs + state → wrong outcome):** R4's Given names "either transport," and the
phase-03 README's own HTTP/Docling/json command is the advertised deterministic consumption path. A
latent defect in any of: (a) the bearer token being attached to the upload-only POST or to the
document download; (b) `path = result["url"].removeprefix(base) if base else result["url"]` when the
server's `public_base_url` host/port does not byte-match the `--url` base (e.g. a run behind a
reverse proxy, or a different host) — `removeprefix` is a no-op, so `http.get` issues a request to an
absolute, possibly unreachable host and the artifact fetch fails; or (c) the `read_resource(SCHEMA_URI)`
/ `_validate_document` calls — would **not** fail CI. It would surface only in the owner's GPU run,
which is `[ ]` unchecked and marked "Result: pending" in the demo README.
**Evidence:** `grep` confirms the only `drive_job` calls are `fmt="text", engine="paddle"` with no
`http` (test_demo_contract_client.py:81,96); `http_helpers.http_process` spawns a real TCP server
capable of receiving a plain `httpx` client (the brief's "either transport" is achievable in CI), yet
the demo client test never uses it; R7's server-side behavior *is* covered (`tests/test_json.py:252`
artifact download, `:295` inline) but that validates the **server**, not the new **client's**
consumption code, which is what phase 03 delivers.
**Note on the task vs the requirement:** Task 1.1's stated verify ("passes against the in-process
fake and the stdio subprocess fixture in CI") was met literally, but R4 — the requirement this phase
delivers — names "either transport," and the HTTP side of the client is the very pairing the brief
flags (http upload-link flow + bearer token + artifact).
**Test that would expose it:** a test that starts `http_process(..., <docling fake launcher>)`,
builds `cc._make_http(f"{base}/mcp")` + a `StreamableHttpTransport` client with `BearerAuth`, and calls
`cc.drive_job(contract, pages=..., fmt="json", engine="docling", http=http, base=base)`, asserting the
artifact download validates against `read_resource(SCHEMA_URI)`.

---

## Nits

- **N1** `tests/test_demo_contract_client.py:112` (`..._over_stdio`): does **not** assert
  `submissions() == 1`, only job-id recovery. `demo_probe._submissions` is a process-global
  (`demo_probe.py:18`) living in the *subprocess*, and `PROBE_JOB_ID` is a constant, so a blind retry
  over stdio is undetectable. The R4 "no blind retry" property is therefore verified only in-process
  (`:109`); the stdio reconcile test verifies recovery alone. (In-process `submissions()==1` is sound.)

- **N2** `check_client.py:204` `_validate_document(http, base, ...)` accepts `http` and `base` but
  never uses either; both call sites pass them. Dead parameters — harmless but misleading about what
  the function touches.

- **N3** `src/scanscribe_mcp/models.py:168` `class UploadedFile(BaseModel)` extends `BaseModel`
  directly, not `ReplyModel`, so it does **not** inherit `extra="forbid"` / `additionalProperties:false`
  (verified: `UploadedFile.model_json_schema()` has no `additionalProperties`; the four reply models
  all have `False`). Docs claim (tool-contracts.md "Consuming a tool") the schema "declares
  `additionalProperties: false`: a reply that grows a field the model never had fails validation" — true
  at the reply level, but a stray key inside a `files[]` item passes validation. Minor looseness + an
  over-broad doc claim.

- **N4** R7's consumption-path prose (tool-contracts.md "Document JSON and the envelope": inline `text`
  parse and `GET url` artifact) is hand-written and guarded only by `test_docs.py:118`'s substring
  check that the URI appears. Nothing regenerates or drift-checks that the inline-vs-artifact
  instructions stay correct; only the behavior (test_json) and the URI presence are pinned.

- **N5** `check_client.py` `main()` accepts `--format {text,markdown,json}` but `drive_job` only
  forwards `format` when `engine == "docling"` (line ~198). A paddle run with `--format json` silently
  ignores the flag (a paddle server would have rejected it with `engine_option`), with no warning.
  Contract-surface mismatch, low impact.

- **N6** `test_the_client_drives_a_whole_job_over_stdio` (test_demo_contract_client.py:90) drops the
  branchable-failure assertion (`pytest.raises(... unknown_job)`) that the in-process twin at `:84-87`
  makes. So R4's "failures surface from `isError` and the code" is exercised only over the in-process
  client, not over the real stdio subprocess.

- **N7** `check_client.py:231-232` downloads the artifact with the same `http` client that carries
  `Authorization: Bearer …`, on a route the docs say needs no token ("the download URL is itself the
  shared secret"). Harmless (extra header on an unauthenticated route), but it is exactly the untested
  bearer-vs-route interaction M1 flags and would not be caught by any CI test.

- **N8** `_await_job` `max_waits=60` with `wait_s=30` (check_client.py:178-184) gives a ~30-minute
  per-run ceiling; correct for a single demo run and the plan promises no specific budget, so no
  mismatch — noted only because the brief names it as a candidate. In CI the fake engine succeeds on
  the first poll, so the budget is never approached.

- **N9** `detect_mode` keys dynamic on `search_tools in list_tools()` (check_client.py:~70). Correct
  for this server (eager hides the reserved tools) and exercised over stdio in both modes via the
  parametrized stdio test's default `--mode detect`, but the detection itself has no direct assertion
  that an eager subprocess yields `dynamic == False`; it is only implicitly correct.
