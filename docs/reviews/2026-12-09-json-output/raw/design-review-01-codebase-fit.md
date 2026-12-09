I found no Blockers, three Majors and four Nits.

The plan's claims about the code and about scanscribe v0.3.0 hold. I checked them in the installed sources:
- `.venv/lib/python3.12/site-packages/scanscribe/output.py:65-93`: `_json` writes `json.dumps(..., ensure_ascii=False, indent=1) + "\n"`, with `SCHEMA_VERSION = 1` at line 27, and it is not in `__all__`.
- `results.py`: `BlockKind` has ten values, and the `Block`, `PageResult` and `DocumentResult` fields are as the plan describes. All the names the plan uses are in `scanscribe.__all__`.
- `jsonschema` 4.26.0 is in `uv.lock:1035`.
- `docker-compose.docling.yml` and `docs/demos/2026-12-09-docling-gpu-check/make_pages.py` exist.
- fastmcp 4.2.4 `resource()` takes `mime_type` (`fastmcp/server/server.py:2200-2236`). The kit's dynamic-discovery search transform passes resources through unchanged (`fastmcp/server/transforms/catalog.py:95-134`), so the resource stays visible over HTTP.
- `uv_build` already ships a non-Python file from the package (`upload_page.html`, read in `service.py`), so `schemas/` follows an existing pattern.

No Decision contradicts an ADR in force. Registering the resource in `service.py` fits ADR-0004, and nothing touches the worker model of ADR-0001 or ADR-0005.

## Major

**M1 · Phase 01 › Tasks 1.3 and 2.3; Plan › D3, R6: no task changes `get_ocr_result`'s reply for a whole result that was cut**
- In `src/scanscribe_mcp/features/get_ocr_result/tool.py:88-108`, the no-range branch never mentions `next_first_page` when text is returned. When text is None, it says "...more than the {limit}-character inline limit, so no text is returned here." Today `ocr_service.py:575-584` only returns a whole result complete or not at all.
- Under D3, a whole JSON result over the limit comes back as pages 1 to k. The current branch would then either report it as the full result ("Job X: N pages, C characters.") with no "continue with first_page=k+1" line, or show the "no text is returned" message.
- Task 1.3 changes only how the result is built. Task 2.3 adds only `schema`, the URL and the schema's name.
- The meaning of `chars`, `first_page` and `last_page` on a cut whole reply is also undefined: today `chars` is the whole result's length.
- Fix: add this to task 2.3 or 1.3 and test the reply text, not only `next_first_page` in the structured content.

**M2 · Phase 01 › Task 1.3 against Tasks 2.1 and 2.2: the order doesn't build**
- Task 1.3's check reads "each reply parsed and validated against the schema".
- The schema file is only added in task 2.1, and `jsonschema` is only declared as a dev dependency in 2.2.
- 1.3's tests can't pass when 1.3 is ticked, and AGENTS.md says "Tick a task only after its tests pass".
- Fix: move 2.1 and the dependency part of 2.2 before 1.3, or validate only in 2.x.

**M3 · Plan › Assumptions ("checked by the R3 test") and Risks; Phase 01 › Task 1.2: the R3 test can't check what the plan says it checks**
- The plan relies on the R3 test to show that re-serializing page objects matches scanscribe byte for byte, floats included.
- R3 runs through the fake engine. `tests/fakes.py:152-161` (`FakeDocumentEngine._page`) makes only a level-1 heading and a paragraph: no `bbox` (floats), no `rows`, no `level=None` on a heading.
- So the R3 check passes without ever exercising floats, nested row lists or nulls for those fields.
- Fix: either extend the fake to produce bbox and rows, or also run the one serializer over R12's every-kind `DocumentResult` and compare it with `export_document(..., "json")`.

## Nit

- **Plan › R9 and Phase 01 › Task 2.3** ("Add `schema` and the download URL"): the URL is already in every HTTP reply (`tool.py:80-84` sets `structured["url"]` whenever a stored document exists, on every branch). R9 is existing behavior to test, not new work.
- **Plan › R14** ("when a client lists tools"): the server lists tools through dynamic discovery even in tests. The existing test finds them with `search_tools` (`tests/test_docling.py:343-346`), so the scenario should say that.
- **Plan › R6 and D3**: the case where a whole JSON result's page 1 alone is over the limit is not specified. Only the range case is ("as for text"). Say whether `next_first_page` is set and what the reply says.
- **Phase 01 › Task 1.4 and 3.1** (`MIME_TYPES` and the attachments row): `mime_type_for` applies to every stored document. Uploaded `.json` files, which uploads accept (`tests/test_upload_jobs.py:252`), will also download as `application/json` instead of `application/octet-stream`. It's harmless because downloads are attachments (`service.py:174`), but the ARCHITECTURE row should mention it.

Files referenced:
- /home/geo/develop/projects/scanscribe-mcp/docs/plans/2026-12-09-json-output/plan.md
- /home/geo/develop/projects/scanscribe-mcp/docs/plans/2026-12-09-json-output/phases/01-json.md
- /home/geo/develop/projects/scanscribe-mcp/src/scanscribe_mcp/features/get_ocr_result/tool.py
- /home/geo/develop/projects/scanscribe-mcp/src/scanscribe_mcp/ocr_service.py
- /home/geo/develop/projects/scanscribe-mcp/src/scanscribe_mcp/documents.py
- /home/geo/develop/projects/scanscribe-mcp/src/scanscribe_mcp/service.py
- /home/geo/develop/projects/scanscribe-mcp/tests/fakes.py
- /home/geo/develop/projects/scanscribe-mcp/tests/test_docling.py
- /home/geo/develop/projects/scanscribe-mcp/tests/test_upload_jobs.py
