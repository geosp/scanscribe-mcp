Implementation review of phase 01 (JSON output), diff a1f2bd2..8913b7d, judged against the contract.

Overall: the code keeps almost every promise. I found one real gap: R11 is missed on the output_path reply. The other findings are test-coverage gaps and duplication, rated Nit.

## Findings

### Major

**M1 · R11 · `get_ocr_result` with `output_path` on a JSON job does not name the schema**
- **Location:** /home/geo/develop/projects/scanscribe-mcp/src/scanscribe_mcp/features/get_ocr_result/tool.py:58-72. The output_path branch returns before `is_json` and `structured["schema"]` are set (lines 79, 91-95).
- **Contract:** R11 says "Given a JSON job, when `get_ocr_result` succeeds, then its structured content has `schema: "scanscribe://schemas/document-v1.json"` and its text names it." The output_path call is a successful `get_ocr_result` call.
- **Failure scenario:**
  1. A stdio Docling server runs a `format=json` job.
  2. The client calls `get_ocr_result(job_id, output_path="/abs/out.json")`.
  3. The reply is `{job_id, output_path, pages, chars, ...}` with the text "Wrote N pages (...) to ...". It has no `schema` field, and the text never names the resource.
  4. A client that reads only this reply has a JSON file and no pointer to its schema.
- **Test that would expose it:** a stdio `fastmcp.Client` test that calls `get_ocr_result` with `output_path` on a JSON job and asserts `structured_content["schema"] == SCHEMA_URI` and that `SCHEMA_URI` is in the message. Today R8's test (`tests/test_json.py`, `test_output_path_writes_the_whole_document`) calls `service.write_result` directly and never touches the tool.

### Nit
- **N1 · R9/R11 (task 2.5):** /home/geo/develop/projects/scanscribe-mcp/src/scanscribe_mcp/features/get_ocr_result/tool.py:133-142 (range whose first page alone is too long) and :143-152 (range cut with next_first_page) carry `*schema`/`*download`, but no tool-level JSON test reaches them. `test_every_json_reply_names_the_schema_and_has_the_url` covers only whole, an uncut range, a cut whole result and a too-long whole result, so removing `*schema` from either line fails no test.
- **N2 · R8 (task 2.4):** the "stdio output_path test" is a service-level call (`service.write_result`), not through the stdio tool, so the tool's output_path path for JSON is not observed (see M1).
- **N3 · R10 (task 1.1):** "the built wheel holds the file" has no test and no recorded output in the diff. uv_build probably includes `src/scanscribe_mcp/schemas/*.json` by default (module-name at /home/geo/develop/projects/scanscribe-mcp/pyproject.toml:53-54), but I couldn't verify that read-only. The GPU demo built the image from source, so it indirectly suggests the file shipped.
- **N4 · D1:** D1 names the new field `Job.header`, but the code adds `Job.json_header` (/home/geo/develop/projects/scanscribe-mcp/src/scanscribe_mcp/jobs.py:94). This is a naming deviation only and is not recorded in the decision log.
- **N5 · D2/D3 reuse:** `_json_result` copies the text path's range check and error message (/home/geo/develop/projects/scanscribe-mcp/src/scanscribe_mcp/ocr_service.py:686-690 vs :646-650). If the text range rules change (for example, clamping last_page), JSON keeps the old rule silently. A shared `_check_range` would keep them in step.
- **N6 · D2 reuse:** `whole_text` (/home/geo/develop/projects/scanscribe-mcp/src/scanscribe_mcp/ocr_service.py:618-620) and `_save_result` (:796-799) each branch on format and call `json_document`/`join_blocks` separately. This extends a pattern that was already there, and R7's test (download == whole_text) would catch drift. Low risk.
- **N7 · D4 (task 1.1):** the literal `scanscribe://schemas/document-v1.json` is repeated outside `SCHEMA_URI`:
  - in the schema's `$id` (/home/geo/develop/projects/scanscribe-mcp/src/scanscribe_mcp/schemas/document-v1.json:3);
  - in /home/geo/develop/projects/scanscribe-mcp/src/scanscribe_mcp/features/start_ocr_job/tool.py:29;
  - in /home/geo/develop/projects/scanscribe-mcp/src/scanscribe_mcp/features/get_ocr_result/tool.py:29;
  - in /home/geo/develop/projects/scanscribe-mcp/src/scanscribe_mcp/server.py:75;
  - in the demo script.

  The test on the descriptions guards the three description strings, but nothing checks that `$id` equals `SCHEMA_URI`. A v2 bump could leave `$id` stale.
- **N8 · task 2.2/2.3 tests:** `exported(factory)` at /home/geo/develop/projects/scanscribe-mcp/tests/test_json.py:127-132 duplicates `exported(factory, format)` at /home/geo/develop/projects/scanscribe-mcp/tests/test_docling.py:34-38. The diff already moved `docling` and `stdio_client` into tests/service_helpers.py, and this one could have gone with them.
- **N9 · task 2.1:** the phase says to put the R1/R2 tests "in `tests/test_docling.py`". They are in tests/test_json.py:139-153 instead. Location only.
- **N10 · plan bookkeeping:** the phase table at /home/geo/develop/projects/scanscribe-mcp/docs/plans/2026-12-09-json-output/plan.md:251 still says `0/11` although all 11 tasks are ticked.
- **N11 · task 1.2:** the uv.lock diff carries marker rewrites beyond adding jsonschema:
  - Windows AMD64 markers are dropped from the nvidia-* dependencies;
  - the cffi/pycparser markers are simplified;
  - a marker is added to cuda-pathfinder;
  - the resolution-markers are reordered.

  This may be uv 0.13.5's normal output, but I can't verify which uv produced it. If a different uv wrote it, `uv sync --locked` in CI could disagree.
- **N12 · notes accuracy:** notes.md says `rows` is null when empty, but scanscribe writes `[]` for `rows=()` (`_block_json` in the installed scanscribe output.py). The schema accepts both, so nothing breaks; the note is just inaccurate.
- **N13 · R7/R9 observability:** the HTTP tests set `ocr.local_paths = True` on an HTTP server to skip uploads (tests/test_json.py:262, :282). The upload path into a JSON job is exercised only by the manual GPU check. That is acceptable, because the storage path doesn't depend on the input kind.

## Promise map (where each one is enforced and tested)

| Promise | Enforced at | Test that would fail without it |
| --- | --- | --- |
| R1 | `FORMATS` at ocr_service.py:84 | `test_a_docling_server_takes_json` |
| R2 | existing refusal at ocr_service.py:443-446 | `test_a_paddle_server_refuses_json` |
| R3 / D1 | `json_pages` at ocr_service.py:149-164 and worker :898-900 | `test_the_whole_result_equals_scanscribes_export`, `test_the_serializer_equals_scanscribe_on_every_kind` |
| D2 | `json_document` at :167-171, used by whole_text, `_json_result` and `_save_result` | serializer equality test |
| D3 cut measure | `json_fit` / `json_page_length` at :174-194 | `test_the_fit_matches_the_written_length` (it is exact, because JSON escapes raw newlines inside strings) |
| R4 | `_json_result` | `test_the_whole_result_equals_...` plus the tool test |
| R5 | `_json_result` | `test_a_range_is_one_document_of_those_pages` |
| R6 (all three scenarios) | `_json_result` :692-701 and tool.py:105-133 | `test_a_long_whole_result_is_cut...`, `test_a_range_is_cut_the_same_way`, `test_a_first_page_over_the_limit...`, plus the tool test (`chars` keeps the whole length, the `first_page=3` line) |
| R7 | MIME_TYPES at documents.py:33 and suffix at ocr_service.py:803 | `test_a_json_result_is_stored_and_served_as_json` |
| R8 | `whole_text` | service-level test only (N2) |
| R9 | `*download` on every path | tool test, partly (N1) |
| R10 / D4 | service.py:165-186, Docling only | `test_a_docling_server_serves_the_schema`, `test_a_paddle_server_has_no_schema` |
| R11 | tool.py:91-95 | tool test, except on output_path (M1) and the range paths (N1) |
| R12 / D5 | — | `test_scanscribes_export_of_every_kind_fits_the_served_schema` (real `export_document`, read through `fastmcp.Client`, every kind with and without level, rows and bbox, a truncated and an undecodable page) and `test_the_schema_lists_exactly_scanscribes_block_kinds` |
| R13 | — | test_docling.py lost only its helpers; no expectations changed |
| R14 | — | `test_descriptions_name_json_and_its_schema_on_docling`; README, ARCHITECTURE (including the attachments row) and the decision log are updated |
| D6 | the text block and structured `text` | — |

Task 4.1's demo record shows the whole result, the download and the 2–3 range validating against the schema served by the server, on self-made pages.

No other mismatches found.
