# Reviews · JSON output with its schema for Docling jobs

## 2026-12-09 · review choices · plan
Owner's choice for this plan: design review round 1 runs the codebase-fit lens only; the implementation review runs the contract lens only (the small profile's default).

## 2026-12-09 · design-review · plan · round 1 · changes-requested
Commit: bd9a7775709accc296f2eb1435478ac0d9d96446 (checks from a clean clone passed: 305 tests)
Reviewers: codebase fit ✅ (owner's choice: codebase-fit lens only)
Raw report: docs/reviews/2026-12-09-json-output/raw/design-review-01-codebase-fit.md

| ID | Sev | Lens | Finding | Resolution |
| --- | --- | --- | --- | --- |
| F1 | Major | codebase fit | No task changes get_ocr_result's whole-result reply for a cut JSON result (next_first_page line, chars/first/last meaning) | fixed: D3, R6, task 2.5 |
| F2 | Major | codebase fit | Task 1.3 validates against the schema before 2.1/2.2 add it and jsonschema | fixed: tasks reordered (schema and jsonschema first, 1.1-1.2) |
| F3 | Major | codebase fit | R3 test via the fake engine never exercises bbox floats, rows or null level, so byte equality is unproven | fixed: Assumptions, task 2.3 (serializer vs export_document on the every-kind result) |
| N1 | Nit | codebase fit | R9/2.3: URL is already in every HTTP reply; test, not new work | fixed: task 2.5 keeps and tests the URL |
| N2 | Nit | codebase fit | R14: tools are found through search_tools (dynamic discovery), not a tool list | fixed: R14 scenario uses search_tools |
| N3 | Nit | codebase fit | R6/D3: whole result whose page 1 alone exceeds the limit is unspecified | fixed: R6 page-1-too-long scenario, task 2.5 |
| N4 | Nit | codebase fit | 1.4/3.1: application/json also applies to uploaded .json files; note it in ARCHITECTURE | fixed: task 3.1 |

## 2026-12-09 · approved · plan (phase 01)

## 2026-12-09 · impl-review · phase 01 · round 1 · changes-requested
Diff: a1f2bd2ce730b319c1e4f290426e0a9b607fe246..8913b7dd3f50e606ff87c18f3d9ee8757e8fa28d (frozen)
Reviewers: contract ✅ (owner's choice: contract lens only)
Raw report: docs/reviews/2026-12-09-json-output/raw/impl-review-01-contract.md

| ID | Sev | Lens | Finding | Resolution |
| --- | --- | --- | --- | --- |
| I1 | Major | contract | R11: get_ocr_result with output_path on a JSON job doesn't name the schema | fixed: test_output_path_through_the_tool_writes_and_names_the_schema (tests/test_json.py); schema_fields (get_ocr_result/tool.py) |
| I2 | Nit | contract | R9/R11: no tool test reaches the range-too-long and cut-range JSON replies | fixed: cut_range and range_too_long in test_every_json_reply_names_the_schema_and_has_the_url |
| I3 | Nit | contract | R8: output_path tested at service level only, not through the tool | fixed: test_output_path_through_the_tool_writes_and_names_the_schema |
| I4 | Nit | contract | R10: "the wheel holds the schema" has no test or recorded output | contested: the wheel built in this session lists scanscribe_mcp/schemas/document-v1.json, and the image served the resource in the manual check (docs/demos/2026-12-09-docling-json) |
| I5 | Nit | contract | D1 names Job.header; code uses Job.json_header | fixed: plan decision log |
| I6 | Nit | contract | D2/D3: _json_result copies the text path's range check and message | fixed: page_range (ocr_service.py); test_a_json_range_out_of_range_is_refused_as_for_text |
| I7 | Nit | contract | D2: whole_text and _save_result each branch on format | accepted: follows the existing per-format pattern; R7's test (download == whole_text) catches drift |
| I8 | Nit | contract | D4: schema $id not checked against SCHEMA_URI; URI literal repeated in descriptions | fixed: $id == SCHEMA_URI asserted in test_a_docling_server_serves_the_schema; the description strings are guarded by test_descriptions_name_json_and_its_schema_on_docling |
| I9 | Nit | contract | 2.2/2.3: exported() in test_json duplicates test_docling's | fixed: exported(factory, format) in tests/service_helpers.py |
| I10 | Nit | contract | 2.1: R1/R2 tests in test_json.py, not test_docling.py as the task says | accepted: the JSON tests sit together in tests/test_json.py |
| I11 | Nit | contract | Phases table still says 0/11 | fixed: Phases table refreshed at done |
| I12 | Nit | contract | 1.2: uv.lock marker rewrites beyond jsonschema; unsure which uv wrote them | contested: relocked with uv 0.13.5 (CI's version); 0.13.5 `uv lock --check` and `uv sync --locked` from a clean clone passed; no package version changed |
| I13 | Nit | contract | notes.md says rows null when empty; scanscribe writes [] for rows=() | fixed: notes.md#sources |
| I14 | Nit | contract | R7/R9: HTTP tests skip uploads via local_paths; uploads only in the manual check | accepted: storage doesn't depend on the input kind; the manual check ran an upload into a JSON job |

## 2026-12-09 · done · phase 01
Verification: every AGENTS.md check from a clean clone of 5cd51ab (326 tests passed). Manual check on the GPU at 5cd51ab, after the review fixes: docs/demos/2026-12-09-docling-json/README.md. CI runs when the PR opens.

## 2026-12-09 · ADR review
ADRs in force reviewed: ADR-0001 to ADR-0006 (none superseded).
Created: ADR-0007 (the server owns the JSON results' schema, pinned to scanscribe's writer), from D4 and D5. D1 extends the Docling plan's D2 (each page kept rendered), a tactical detail recorded in ARCHITECTURE.md; D2, D3 and D6 are details of this change.
