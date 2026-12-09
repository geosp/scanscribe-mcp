## Implementation review: phase 01 of the docling-engine plan (diff 190c809..53c2e38)

I found no Blocker or Major issues. Every delivered requirement has code that enforces it, and all but R2 have a test that would fail without that code. Everything below is a Nit. I read the code and checked it against the installed scanscribe v0.3.0 source (`api.py` `extract_source`, `output.py` writers). I did not run anything.

### Promise map

**R1** (Paddle unchanged)
- Enforced at: `ocr_service.py` `options()`, where the Paddle branch keeps the old checks, and `results.py:48-49`, which keeps the old field order.
- Test: the existing suite, whose assertions this diff does not touch. `test_paddle_jobs_report_no_flagged_pages` also covers it.

**R2** (no docling extra beside cpu or gpu)
- Enforced at: `pyproject.toml` conflicts rule `[{cpu},{gpu},{docling}]`.
- Test: none in pytest or CI (see Nit 1).

**R3** (Docling server reads with Docling)
- Enforced at: `ocr_service.py` `_process`, the `extract_source` branch (around line 797).
- Test: `test_the_result_equals_scanscribes_export`, which asserts `batches == [[1,2,3,4],[5,6]]`.

**R4** (engine loads once, reloads after an error)
- Enforced at: `_engine_for` (line 873), and `_TrackedDocumentEngine.failed` followed by `_drop_engine`.
- Test: `test_the_engine_loads_once_and_reloads_after_an_error`.

**R5** (format chosen at start; result equals the export)
- Enforced at: `document_block` / `join_blocks` (`ocr_service.py:125-139`), `result()` and `whole_text`.
- Tests: `test_the_result_equals_scanscribes_export` (both formats), `test_a_markdown_page_range_keeps_its_page_numbers`, `test_output_path_writes_the_markdown`.

**R6** (Paddle accepts only text)
- Enforced at: `options()`, the `format != "text"` refusal, which names Paddle.
- Tests: `test_paddle_accepts_only_text`, `test_start_ocr_job_refuses_markdown_on_paddle`.

**R7 / R8** (Docling refuses columns and lang)
- Enforced at: the Docling branch of `options()`.
- Tests: `test_docling_refuses_columns_and_lang`, plus the tool-level columns test.

**R9** (flagged pages reported)
- Enforced at: `_process`, which collects the flagged page numbers, and `results.py` `flagged_pages`, which `job_fields` and `get_ocr_result` both use.
- Test: `test_flagged_pages_are_reported_by_both_tools`.

**R10** (watchdog names the batch)
- Enforced at: `ocr_service.py` around line 922.
- Test: `test_the_watchdog_names_the_batch`.

**R11** (cancel stops after the batch)
- Enforced at: `on_page` → `_check_cancel`. scanscribe calls `on_page` before page 5 joins the next batch (`api.py:90-96`).
- Test: `test_a_cancel_stops_after_the_batch`.

**R12** (missing docling extra stops the server)
- Enforced at: `service.py` `check_engine_installed`, called from `server.py:161`. The kit's `run()` logs a `ValueError` as one "Configuration error" line and exits 1. `create_asgi_app` runs the same check.
- Test: `test_a_missing_docling_extra_stops_the_server`.

**R13** (no GPU fails the job, not the server)
- Enforced at: `except ScanscribeError` (line 662). The factory is not tracked and `_engine` stays None, so the next job calls the factory again.
- Test: `test_no_gpu_fails_the_job_not_the_server`.

**R17** (tests never load an engine stack)
- Enforced at: `tests/paddle_guard.py`, which now also covers torch, torchvision, transformers, docling_core and `scanscribe.docling_engine`.
- Test: `test_guard_fails_a_session_that_imports_the_docling_stack`.

**Decisions**
- **D1:** the default-columns check is in `config.py:132`, tested by `test_docling_refuses_default_columns_above_one`. The injected-factory skip and the Paddle no-check are tested by `test_the_check_is_skipped_...`.
- **D5:** Docling replies, logs and `meta.json` carry no lang or columns. I checked every use of `options.lang` and `options.columns` in `src/`: `job_fields`, the start reply, the queued log, the engine-loaded log, `_save_result` metadata, and the worker-started log. All of them branch on the engine. Tested by `test_flagged_pages_are_reported_by_both_tools` and `test_a_markdown_result_downloads_as_markdown`.
- **D6:** Paddle jobs leave out both lists (`results.py:73`).
- All new scanscribe names used are in `scanscribe.__all__` (I checked).

### Nits
1. **R2, `pyproject.toml:56-58`:** no test or CI step runs `uv sync --extra docling --extra gpu`, so dropping `docling` from the conflicts rule would pass every check until a lock or user sync. Task 1.1 verified it by hand, which you may judge enough.
2. **D1/R12, `service.py:49`:** `DOCLING_MODULES` is torch, transformers and docling_core, without torchvision, which notes.md#sources lists among the imports `load_document_engine` needs. An environment missing only torchvision passes the start-up check, and every job then fails at load. This is unlikely with the extra installed.
3. **D2, `ocr_service.py:553-565` and `jobs.py:89-92`:** D2 says the job keeps per-page blocks. Paddle jobs still keep `pages` (lines), and their result is rebuilt with `page_block` / `format_pages` on each request, so there are two result paths: `whole_text` (`format_pages` vs `join_blocks`) and `_save_result:699-703`. This may be intentional, to keep R1, and both paths are tested.
4. **D2 reuse, `ocr_service.py:131` vs scanscribe `output.py:37-43` (`_text`) and `46-52` (`_markdown`):** `document_block` copies scanscribe's private writer rules. If scanscribe changes its writers, the server drifts. The parametrized export-equality test would catch that on a pin bump, so the risk is low.
5. **Task 2.3 reuse, `ocr_service.py:170-186` vs `151-167`:** `_TrackedDocumentEngine` repeats `_TrackedEngine`'s try/except/failed pattern. A future change to how the error is tracked (D3) has to be made twice.
6. **Task 2.2 reuse, `ocr_service.py` Docling branch dpi check (around line 386) vs Paddle's (around line 399):** the dpi range check and its message appear twice and can drift apart.
7. **D5, `ocr_service.py:883`:** `_engine_for` picks the Docling factory on `lang is None`, not on `options.engine`. It is correct today, because only Docling jobs have a None lang, but it couples the two implicitly.
8. **D5, `service.py:83-86` and `ocr_service.py:196`:** the default `load_document_engine` is set in both places. The injected flag lives only in the service, so a direct `OcrService` user gets no R12 check. This does not matter today.
9. **R10, `ocr_service.py:922-925`:** when the watchdog fires between `on_page(5)` and `on_page(6)` (page 6 still rendering, batch not yet read), the message says "the batch of page 5 (reading it, …)". It is roughly right. Only a 4-page batch size is tested.
10. **R1, `server.py:65-90` and `start_ocr_job/tool.py:23-24`:** Paddle's instructions are re-wrapped, its `start_ocr_job` description gains a sentence, and the lang and columns field descriptions change. This is agent-facing text, not tools, results or errors, and no existing test asserts it.
11. **Task 2.3, `ocr_service.py:545-550`:** `succeeded_pages` is no longer called anywhere in `src/` or `tests/` (grep). It is dead code.

### Files
- /home/geo/develop/projects/scanscribe-mcp/src/scanscribe_mcp/ocr_service.py
- /home/geo/develop/projects/scanscribe-mcp/src/scanscribe_mcp/service.py
- /home/geo/develop/projects/scanscribe-mcp/src/scanscribe_mcp/server.py
- /home/geo/develop/projects/scanscribe-mcp/src/scanscribe_mcp/results.py
- /home/geo/develop/projects/scanscribe-mcp/src/scanscribe_mcp/config.py
- /home/geo/develop/projects/scanscribe-mcp/tests/test_docling.py
- /home/geo/develop/projects/scanscribe-mcp/tests/paddle_guard.py
- /home/geo/develop/projects/scanscribe-mcp/pyproject.toml
