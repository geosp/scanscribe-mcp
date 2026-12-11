VERDICT: passed
Counts: Blockers: 0, Majors: 0, Nits: 6

# Phase 02 impl-review round 2 · failure lens

Reviewed revision: `b2765c2` (diff `48e9e2a..b2765c2`; round-1 fixes in `eb3c79c..b2765c2`).
Lens: what happens when a unit stops partway and runs again — throw mid-way, process death,
partly-applied write, leftover state under the same key, cancellation (including while
waiting), overlapping runs. Read-only except this report; `git diff` worked; tests were run
with `--locked -p no:cacheprovider` (repo left clean): full suite 399 passed (dynamic mode),
`tests/test_contract.py tests/test_errors.py --tool-discovery eager` 54 passed.

The durable-state machine is still untouched by this diff: the worker loop
(`ocr_service.py:_work/_run`, from ocr_service.py:745), `JobTable` locking, `DocumentStore`
atomic writes and the upload-grant lifecycle get exception-type substitutions only, no
ordering change. The new material is the reply/error mechanism: `tool_errors` now
*captures* exceptions instead of re-raising, and `finish` returns an error `ToolResult`
(results.py:41-87). Findings below are about that mechanism and its wiring; each prior
finding is verified where the diff touched it.

## 1. Units traced (start → completion, every await and side effect, helpers included)

- **`start_ocr_job`** (`features/start_ocr_job/tool.py:75-107`, one guard around everything):
  `ocr.start_job` (`ocr_service.py:351-424`): pure checks (raise coded errors, no state) →
  input resolution (`_local_input`/`_upload_input`/`_document_input`, read-only; refusals
  leave the link open) → `with self._admission:` stuck-check + `table.submit` — first and
  only persisted state, the queued job (`ocr_service.py:400-403`, `jobs.py:140-152`) →
  `grant.snapshot` + `uploads.close` (ocr_service.py:404-407) → `job_reply` + `reply`
  build. No awaits at all. Failure before submit: nothing persisted; retry/fresh run sees
  an unchanged table. Failure after submit: covered by round-1 N4/N7 (decided; I bring no
  new evidence — the post-submit lines are attr assignments plus `model_dump` over
  already-validated model fields, results.py:127-129, 175-186).
- **`get_ocr_job`** (`features/get_ocr_job/tool.py:40-55`): poll loop `ocr.get_job`
  (read-only, `jobs.py:155-159` under `_lock`; expiry `ValueError`-family raised at
  `jobs.py:289-293`) with the only awaits `await asyncio.sleep` now inside the guard, then
  `job_reply`/`job_summary`/`reply`. Throw mid-wait (job expires during a `wait_s`): maps
  to `unknown_job` with `details={"job_id"}` — a returned error, no state change; a retry
  reads the same empty table entry (still absent). Death: in-memory state is all lost by
  design (plan Rollout: no stored state), a fresh run's client gets `unknown_job` codes.
- **`check_upload`** (`features/check_upload/tool.py:40-92`): now fully guarded (it had no
  guard pre-diff). Reads `links.get` → poll loop (awaits `asyncio.sleep`, read-only on the
  grant) → `store.get` per file → `UploadStatusReply` build. No writes; the only side
  effect anywhere is TTL-driven. Same resume story as above. The newly added guard is a
  strict improvement: an unexpected crash used to escape as a raw exception (fastmcp
  generic text that could carry the exception message), and now keeps paths out
  (results.py:78-79) with text-only parity preserved.
- **`get_ocr_result`** (`features/get_ocr_result/tool.py:67-173`): write branch —
  `check_local_paths` → coded `InvalidArgumentsError` for the page-range combination →
  `ocr.write_result` (the only side effect; `write_replacing` is temp-file + `os.replace`,
  ocr_service.py:734, 1111: death between leaves an orphan uniquely named temp file no
  later run touches; a retry rewrites idempotently) → re-reads (`page_blocks`, `get_job`)
  → build. A throw after the rename returns an error although the file is written; the
  resume is a fresh call that rewrites atomically — safe. Read branch — all reads
  (`result`, `result_document`, `get_job`) then branch builds; the reply build sits
  inside the guard, so a model-drift `ValidationError` is caught text-only (see N4).
- **`cancel_ocr_job`** (`features/cancel_ocr_job/tool.py:30-54`): `table.cancel` is the
  single side effect and idempotent under overlap/retry (queued → `cancelled` once; a
  re-cancel returns `changed=False`; `jobs.py:161-177`); reply build after it cannot
  half-cancel.
- **`create_upload_link`** (`features/create_upload_link/tool.py:37-70`): `uploads.create`
  mints token+grant (unique `upload_id`, so no same-key leftover; round-1 N7 decided);
  the new capacity refusal `OpenLinksExceededError` raises **before** minting
  (`uploads.py:96-102`), so a `open_links_exceeded` run persists nothing and the next
  fresh run reads an unchanged link table.

Cancellation, all waiting units: `tool_errors` catches `Exception` (results.py:55), and
`asyncio.CancelledError` is a `BaseException`, so a cancelled `wait_s` propagates past the
guard and `finish` is never reached — correct (decided N6; not re-raised). Overlap: two
runs serialize through `JobTable._lock` (`jobs.py:131,140,157,167`) and the `_admission`
lock (ocr_service.py:400); ids are `uuid4`/`secrets` everywhere, so a previous run can
never leave state under the same key.

## 2. Reused helpers — read at source, not assumed

- `JobTable.submit` raises `QueueFullError` **before** mutating `_jobs`/`_queue`
  (jobs.py:140-147) → `queue_full`/`service_stuck` never leave a half-queued job.
- `JobTable._find` raises `UnknownJobError` with `details={"job_id"}` under the lock
  (jobs.py:289-293).
- Kit `OutputValidationMiddleware.on_call_tool` returns error results untouched
  (`validation.py:159-160`), and FastMCP itself never re-checks a returned
  `structuredContent` against the tool's schema (kit docstring validation.py:6-7), so the
  new returned `{"error": …}` envelope is not re-validated against the `extra="forbid"`
  job schemas — the mapper's core assumption holds.
- FastMCP `ToolResult(content=<str>, is_error=True)` converts the string to a text block
  and maps `is_error` to `CallToolResult.is_error` (fastmcp/tools/base.py:162-181), so a
  returned error reaches the client as `isError: true` without raising.
- Worker path unaffected by the exception re-parenting: the worker still catches
  `InputRefused` (ocr_service.py:773) — same class object, now re-parented under
  `ToolProblem` (uploads.py:367-371); the only other `except ValueError` catchers wrap
  narrow `int()`/JSON parses (service.py:223-225, documents.py:161-164) that no
  `ToolProblem` can reach.

## 3. Round-1 fix verification (per the brief)

- **M1 (envelope for coded subclasses only) — fixed, complete.** The mapper now gates on
  `isinstance(exc, ToolProblem)` (results.py:69-74); a bare `ValueError` or a pydantic
  `ValidationError` falls to the text-only `<tool> failed (<Class>)` branch
  (results.py:78-79), pinned by `test_an_unmapped_value_error_is_text_only`
  (test_errors.py:272-290, run green). The previously bare link-cap `ValueError` is now
  `OpenLinksExceededError` with `details={"max_links"}` (uploads.py:99-102, errors.py:84-87),
  driven end-to-end (test_errors.py:197-205) and added to the documented code set
  (test_errors.py:321-341, notes.md#d4). I grepped the whole package: every remaining
  `raise ValueError` is a startup/config path (`config.py:118-133`, `server.py:174`,
  `service.py:146`, `uploads.py:581` `WorkDir.acquire`) unreachable from the six tools —
  the coded-exception rule holds for every synchronous caller-facing failure.
- **M2 (cut-JSON reply never validated) — fixed for what M2 claimed; one residual
  coverage gap, raised as Nit 1 below.** A real cut-JSON payload (4-page docling JSON job,
  `max_inline_chars=800`) is now produced in `_edge_payloads` (test_contract.py:427-437)
  and pinned by `test_the_cut_json_reply_validates_with_text_and_next_page`
  (test_contract.py:534-548), which asserts `text` non-null, `next_first_page >= 2` and the
  schema URI, then validates against the advertised schema in both discovery modes. I ran
  both parametrizations: green in dynamic and eager, and the `>= 2` bound makes the test
  fail-loud if the branch ever falls to zero-fit or whole-fit (the false-green shapes).

## 4. Findings

No Blocker and no Major: none of the throw / death / partial-write / leftover-key /
cancellation / overlap scenarios produces a wrong result, corruption, duplicate, path
leak or stuck state, and both round-1 Majors are fixed and verified above.

### Nits (one line each: location — what — why)

1. `tests/contract_fixtures.py:213,266` — the capture still uses `max_inline_chars=200`,
   so the cut-JSON reply is schema-validated but never parity-recorded in
   `tests/fixtures/replies.json`; a future refactor dropping `chars` or rewording inside
   the cut branch would pass CI; why Nit: M2's false-green core is fixed and the new test
   pins the four shape keys — test to expose: add the 800-char case to `capture()` and
   re-record the goldens from the pre-change tree (`2711a5d`).
2. `features/check_upload/tool.py:47` + `ocr_service.py:522,549-551,562` —
   `UnknownUploadError` raises carry no `details={"upload_id"|"doc_id"}` while the
   analogous `unknown_job` carries `details={"job_id"}` (jobs.py:292-294); asymmetric
   caller-safe recovery data under D4 (the caller did send the id, so the practical cost
   is low).
3. `ocr_service.py:733-737` — a write failure (e.g. `ENOSPC`) is coded
   `invalid_arguments` (a caller-argument bucket) for `cannot write … (OSError)`; a
   code-branching client may not retry a transient I/O fault — text keeps the OS class,
   stdio-only surface, and the pre-change text was identical.
4. `results.py:55-56,78` — the captured exception is never logged with a traceback
   (`logger.warning` names only the class); a server-side reply-model drift now surfaces
   as `<tool> failed (ValidationError)` with no stack anywhere (pre-change `ValueError`s
   were chained and fastmcp-logged) — an R22-justified, documented choice, noted as a
   debuggability regression.
5. `src/scanscribe_mcp/jobs.py:21` — `__all__ = ["QueueFullError", "UnknownJobError"]`
   still narrows the module's star-import surface (round-1 N1, contested by the engineer;
   no runtime effect here since nothing star-imports).
6. `tests/test_errors.py:336-340` — the documented-code-set test scans `vars(errors)`
   only, so `InputRefused` (a `ToolProblem` subclass living in uploads.py:367) is outside
   its coverage; no drift today since it reuses `invalid_arguments`, but the check
   overstates the "exactly the documented set" claim.

### Non-findings verified (acceptable / not attributable to this diff)

- Duplicate-job-after-submit, orphan upload grant, `finish`'s assert, and cancellation
  propagation are round-1 N4/N7/N5/N6 — decided; I bring no new evidence beyond the
  traces above (the post-submit code path is assignment-only; the capacity raise moved to
  *before* minting, which strictly reduces the orphan window to `UploadLink*` refusals,
  which never mint).
- `expires_in_s` parity: `ttl_s` is a float, so `600.0` in the goldens matches the
  model-dumped wire; the parity suite (recorded at `2711a5d`, before the typed-model
  commit `902b0ae`) is green — provenance checked in branch history.
- `flagged` truthiness: `flagged_pages` always returns a two-key dict for a
  docling-succeeded job, so `if flagged:` sets both keys exactly as the pre-change
  `**flagged` spread did (results.py:132-139).
- `check_upload` gained a guard it never had: unmapped crashes change wire text from
  fastmcp's generic message to the sanitized `check_upload failed (Class)` — text-only
  semantics conserved and path exposure reduced (R22), consistent with the one-funnel
  mapper (D4).
