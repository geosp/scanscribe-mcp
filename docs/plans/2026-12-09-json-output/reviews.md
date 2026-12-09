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
