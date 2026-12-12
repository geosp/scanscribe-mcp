Review of phase 02 failure lens.

Reviewed revision: `588fde2`; diff base `48e9e2a` (`git diff 48e9e2a..588fde2`).
Lens: what happens when a unit stops partway and runs again (throw mid-way, process
death, partly-applied write, leftover state under the same key, cancellation, overlap).
Read-only; `git`/`Read`/`Grep`/`Glob` and one `uv run` for `ToolError.__mro__` only.

## Scope of the diff against this lens

The diff adds `errors.py` (typed `ValueError` subclasses), `models.py` (reply models),
routes every tool's reply construction through the models, and **rewrites the failure
path**: `results.tool_errors` stops re-raising and instead *captures* the exception, and
`finish()` returns an error `ToolResult`. It also swaps every caller-facing
`ValueError(...)` for its coded subclass.

Crucially, the durable-state machine is **untouched**: the worker loop and result save
(`ocr_service.py:_run`/`_save_result`/`_process`), the in-memory `JobTable` queue and
its locking (`jobs.py`), the atomic document store write (`documents.py`), and the upload
grant lifecycle (`uploads.py`) get only exception-type substitutions, no ordering change.
So the failure properties of those units are the same as before this diff; I traced them
to confirm the diff does not *newly* expose one, and they are clean. The findings below
are about the new reply/error mechanism.

## Long-running units and their awaits / side effects (traced)

- **`start_ocr_job`** (`features/start_ocr_job/tool.py:75-107`): body now entirely inside
  `tool_errors`. Inside `ocr.start_job` (`ocr_service.py:351-431`) the side effects in
  order are: option/path checks (pure, raise *before* any state → `jobs.py`/`ocr_service`
  raises; nothing persisted) → `new_job_id()` → input resolution
  (`_local_input`/`_upload_input`/`_document_input`; read-only, may raise `UnknownUpload`/
  `InputRefused`/`InvalidArguments`, link stays open) → `with self._admission: if _stuck
  raise; job = table.submit(...)` — **first persisted state, the job is queued**
  (`jobs.py:137-153`) → on success `grant.snapshot = ...; uploads.close(grant)`
  (`ocr_service.py:404-407`) → return → the tool then builds `job_reply(...)` and
  `reply(...)`. Failure before submit → error, no state. Failure *after* submit → see N1.
- **`get_ocr_job`** (`features/get_ocr_job/tool.py:40-55`): poll loop with `await
  asyncio.sleep` now inside `tool_errors`; read-only (`table.get`), no side effect. A
  cancellation raises `CancelledError` (BaseException) at the `await`; `tool_errors`'s
  `except Exception` (results.py:52) does not catch it, so it propagates past `finish` and
  no error result is fabricated — correct. `get_job` raising mid-wait (job expired) maps
  to `unknown_job` now (was a text-only `ToolError`) — a better, parity-conserving result.
- **`check_upload`** (`features/check_upload/tool.py:40-90`): poll loop with `await`
  inside `tool_errors`; read-only on the grant/store, no persisted state. Same cancellation
  passthrough as above. No partial-write surface.
- **`get_ocr_result` (write branch)** (`features/get_ocr_result/tool.py:67-89`): `write_result`
  does the only side effect: `write_replacing` (ocr_service.py:1111-1121) writes a uniquely
  named temp file then `os.replace` — atomic; a process death between temp-write and rename
  leaves an orphan `.name.<hex>.tmp` that no later run touches (a fresh random temp name
  each call, `secrets.token_hex(4)`), and a retry renames cleanly over the target. After the
  rename the tool re-reads `page_blocks`/`get_job` to build the reply; a throw there surfaces
  as an error although the file is already written — but a retry rewrites idempotently, so
  resume is safe. No coded error in this branch reports a partial state, and none should.
- **`cancel_ocr_job`** (`features/cancel_ocr_job/tool.py:30-54`): `table.cancel` is the only
  side effect (`jobs.py:161-177`), and it is idempotent under overlap/retry (a re-cancel of
  an already-`cancelled`/`running` job returns `changed=False`). Reply construction after it
  cannot leave a half-cancelled job. Unchanged semantics.
- **`create_upload_link`** (`features/create_upload_link/tool.py:37-70`): `uploads.create()`
  mints a fresh token+grant (new state, unique `upload_id`). A throw after it returns a
  grant but no reply → orphan grant until TTL; every retry mints a *new* link (no key
  collision), so resume is safe — see N4.

Reused-helper behavior relied on, with citations:
- `JobTable.submit` raises `QueueFullError` **before** mutating `_jobs`/`_queue`
  (`jobs.py:142-152`), so a `queue_full`/`service_stuck` (admission lock + `_stuck` check
  held in `ocr_service.py:400-403`) never leaves a half-queued job.
- `JobTable.finish` returns False and changes nothing once a job has left `running`
  (`jobs.py:234-247`); the worker deletes an orphan result document when it loses that race
  (`ocr_service.py:779-803`) — pre-existing, untouched.
- `DocumentStore.save` writes a hidden `.upload.part` and `os.replace`s on commit, aborting
  on any `BaseException` (`documents.py:124-133`, `PendingDocument.commit` `documents.py:97-104`),
  and `get`/`purge` ignore `.`-prefixed part files (`documents.py:151-154`, `173-187`) — so a
  partly-applied upload or a death mid-save leaves an invisible folder that retention reaps.
- `fastmcp` `ToolError.__mro__` is `ToolError → FastMCPError → Exception` (verified live), **not**
  a `ValueError`, so the mapper's branch order in `results.py:62-77` (ValueError first,
  ToolError second) is correct: a raised `ToolError` is not mis-tagged `invalid_arguments`.

## Findings

No Blocker and no Major under the failure lens: the diff does not introduce a wrong-result,
corruption, duplicate, path-leak or stuck-state outcome on the throw / death / partial-write /
leftover-key / cancellation / overlap scenarios. Several latent or unchanged windows are below
as Nits for the engineer to accept or contest.

### Nits (one line each: location — what — why)

- **N1** — `features/start_ocr_job/tool.py:75` + `ocr_service.py:400-407`, R4 / plan Risk
  "start_ocr_job retried after a failure could duplicate a job": if the job is queued and the
  upload link closed but the *typed reply build* then throws, the new mapper returns an error
  **without a `job_id`** (`_error_result` adds `details` only when `exc.details` is set,
  `results.py:69-72`; a pydantic/programming throw carries none), so a client cannot reconcile
  per R4 and a blind retry reuses `grant.snapshot` (`ocr_service.py:404`) to start a duplicate
  job — acceptable/unverifiable today because every *coded* start error is raised before submit
  and the parity fixtures show `job_reply` accepts every value the code produces, so the throw
  is a should-never-happen; test to expose: monkeypatch a model field to reject a produced value
  after `submit` succeeds and assert the error's `details` carries the job id.
- **N2** — `results.py:84` `finish`: `assert call.result is not None` runs *outside* the guard,
  so a future tool body that completes the `with` without assigning `call.result` raises an
  unguarded `AssertionError` (an unstructured 500-style error, not a coded one) — unreachable for
  all six current tools (each assigns `call.result` as its last statement, or returns per-branch)
  — Nit as a maintenance trap; test: a stub tool that exits the `with` with `call.result` unset.
- **N3** — `results.py:62` `isinstance(exc, ValueError)` catches Pydantic `ValidationError` (a
  subclass), so a server-side model/programming fault during reply construction surfaces to the
  client as a coded `invalid_arguments` (blaming the caller) rather than a server fault — currently
  unreachable (no builder ever passes an out-of-domain value, and `extra="forbid"` never fires
  because every key `job_fields`/builders produce is a declared field) — Nit.
- **N4** — `features/create_upload_link/tool.py:42` `uploads.create()` mints a grant before the
  reply is built; a later throw (now *returned* as an error rather than crashing) leaves an orphan
  grant until TTL — but each retry gets a fresh `upload_id` so there is no same-key leftover and
  no duplicated work — unchanged side effect from before the diff, Nit.
- **N5** — `features/check_upload/tool.py:48` / `get_ocr_job/tool.py:43`: the `await asyncio.sleep`
  wait now sits inside the broad `except Exception`; cancellation is correctly *not* swallowed
  (`CancelledError` is `BaseException`) and `finish` is never reached, but no test drives a cancel
  mid-`wait_s` to pin that contract — coverage Nit; test: cancel the `call_tool` task during a
  `wait_s` poll and assert `CancelledError` propagates with no error result emitted.

### Non-findings verified (acceptable, not attributable to this diff)

- Process death between `_save_result` (`ocr_service.py:805-837`) and `table.finish`
  (`ocr_service.py:779`) leaves an orphan stored result document; it is unreferenced by any job
  after a restart (jobs are in-memory only — no stored-state machine, per plan Rollout) and is
  deleted by `purge` after `RETENTION_DAYS` (`ocr_service.py:855-876`, `documents.py:173-187`).
  `ocr_service.py`/`jobs.py`/`documents.py` are not changed by this diff, so this is not a
  finding against the review.
- `job_id`/`upload_id`/document ids are `uuid4().hex` everywhere (`jobs.py:112-113`,
  `uploads.py:101`, `documents.py:137`), so a previous run can never leave state under the same
  key; overlap is serialised by `JobTable._lock` and the `_admission` lock (`jobs.py:131`,
  `ocr_service.py:317,400`). Unchanged.
- The mapper's `details` is built only from `exc.details`, which every `ToolProblem` sets to ids
  or limits (`errors.py`, `jobs.py:146,293`) — no server path; the unmapped branch stays text-only
  and path-free, pinned by `tests/test_errors.py:237-258`. R8/R22 boundaries are unchanged
  (auth/hidden/upload-path rules untouched).
- `reply()` dumps `mode="json", exclude_unset=True, by_alias=True` (`results.py:178`), so
  always-assigned nullable fields (`text`, `next_first_page`, `first_page`/`last_page`) stay
  present-null and branch-specific fields stay absent, reproducing the audited key sets (captured
  pre-change in `tests/fixtures/replies.json`); `expires_in_s` is a `float` already (`ttl_s`,
  `uploads.py:84`, fixture `600.0`), so no int→float wire drift.

VERDICT: PASS
