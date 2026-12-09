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
| I1 | Major | contract | R11: get_ocr_result with output_path on a JSON job doesn't name the schema | open |
| I2 | Nit | contract | R9/R11: no tool test reaches the range-too-long and cut-range JSON replies | open |
| I3 | Nit | contract | R8: output_path tested at service level only, not through the tool | open |
| I4 | Nit | contract | R10: "the wheel holds the schema" has no test or recorded output | open |
| I5 | Nit | contract | D1 names Job.header; code uses Job.json_header | open |
| I6 | Nit | contract | D2/D3: _json_result copies the text path's range check and message | open |
| I7 | Nit | contract | D2: whole_text and _save_result each branch on format | open |
| I8 | Nit | contract | D4: schema $id not checked against SCHEMA_URI; URI literal repeated in descriptions | open |
| I9 | Nit | contract | 2.2/2.3: exported() in test_json duplicates test_docling's | open |
| I10 | Nit | contract | 2.1: R1/R2 tests in test_json.py, not test_docling.py as the task says | open |
| I11 | Nit | contract | Phases table still says 0/11 | open |
| I12 | Nit | contract | 1.2: uv.lock marker rewrites beyond jsonschema; unsure which uv wrote them | open |
| I13 | Nit | contract | notes.md says rows null when empty; scanscribe writes [] for rows=() | open |
| I14 | Nit | contract | R7/R9: HTTP tests skip uploads via local_paths; uploads only in the manual check | open |
