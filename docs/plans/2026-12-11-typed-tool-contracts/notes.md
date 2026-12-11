# Notes · Discoverable, typed MCP tool contracts

## audit · Contract inventory (2026-12-11, `main` @ f4e3536)

All six tools return `fastmcp.tools.ToolResult` built by `results.reply()`: a first text
block (joined summary lines), optional further text blocks, plus
`structured_content = {**fields, "message": <first block>}`. Verified live under eager
`tools/list`: every one of the six advertises `outputSchema=NONE`; in dynamic mode the
catalog sits behind `search_tools`/`call_tool` (`call_tool` itself is untyped legacy).

Structured fields per tool (key presence exactly as the code produces it):

| Tool | Always present | Conditional (set only when…) | Text blocks |
| --- | --- | --- | --- |
| `start_ocr_job` | `job_id`, `state`(queued), `input`, engine group — docling: `engine`, `format`, `dpi`; paddle: `lang`, `dpi`, `columns`; `message` | `page_images` (input is a folder, count known), `files` (took uploaded files) | summary |
| `get_ocr_job` | as `start_ocr_job` minus `page_images`/`files` | `truncated_pages`+`unreadable_pages` (docling + succeeded), `step`(3-enum) while running, `page`, `total`, `page_seconds` (running with page), `device`, `error` (failed/expired), `queued_seconds` (queued), `run_seconds` (started) | summary |
| `cancel_ocr_job` | as `get_ocr_job` + `cancel_requested` (bool) | same optionals | summary |
| `get_ocr_result` (read) | `job_id`, `pages`, `first_page`, `last_page`, `next_first_page` (nullable, always present), `inline`, `text` (nullable, always present), `message` | `schema` (json jobs, the resource URI), flagged pages (docling succeeded), `chars` (whole-request), `document`+`url` (HTTP whole-text artifact) | summary; whole/range result also returns the raw OCR text as a second block |
| `get_ocr_result` (write, stdio) | `job_id`, `output_path`, `pages`, `chars`, `message` | `schema`, flagged pages | summary |
| `create_upload_link` | `upload_url`, `upload_id`, `expires_in_s`, `max_files`, `max_bytes`, `message` | — | summary (link + curl usage) |
| `check_upload` | `upload_id`, `files` (items `{id, filename, size}`; may be `[]`), `in_progress`, `remaining`, `expired`, `closed`, `message` | — | summary |

Errors today: `results.tool_errors` maps caller-facing `ValueError` to `ToolError(text)`
and everything else to `<tool> failed (<Class>)` (R22: text never holds server paths);
`check_upload` and `create_upload_link` also raise `ToolError` directly (wrong transport,
unknown `upload_id`). All reach clients as `isError: true`, text-only.

Input `kind` values seen in `ocr_service.py`: `folder`, `file`, and the upload/plan kinds
(pdf, zip) — phase 02 task 2.1 pins the final enumeration against the code.

`input` kinds, states (`queued`, `running`, `succeeded`, `failed`, `cancelled`,
`expired` — `JobState` StrEnum) and steps (`checking pages`, `loading engine`,
`recognizing` — `Step` StrEnum) enumerate exactly today; reply models reuse them.

## D1 · Kit v0.4.0 adoption evidence

- Release v0.4.0 published 2026-12-11; its CHANGELOG closes breaking+added items the
  issue's prerequisite names (server-side typed-output validation, exact-name search,
  `docs/CONTRACT.md`, contract client example).
- `BaseMCPServer` diff 0.3.0→0.4.0 (diffed installed 0.3.0 against the v0.4.0 tag): the
  only change is `create_mcp_app()` adding `OutputValidationMiddleware` last. No API
  break for `ScanscribeMCPServer`.
- Kit deps now include `jsonschema>=4.20` and `referencing>=0.28.4`; FastMCP window
  `>=4.1.3,<4.3`. Installed FastMCP is 4.2.4, inside the window; CI pins stay as-is.
- Migration steps from CONTRACT.md: (1) eager-mode pre-check of every tool before adding
  schemas — a plain success breaking a schema becomes `isError`; today no tool has a
  schema, so the pre-check proves the upgrade itself is behavior-neutral; (2) clear
  response caches filled under 0.3 — no-op here: no `cache.py` import, no middleware
  registered anywhere in `src/` (verified by grep).

## D2 · Why explicit `output_schema=` instead of model returns

Verified in the installed FastMCP 4.2.4 source:

- `tools/function_tool.py` (~l.388-400): an explicit `output_schema=` overrides the
  derived one and must be an object schema; a `ToolResult`-annotated handler derives no
  schema of its own, so explicit + `ToolResult` is the supported combination (CONTRACT.md
  "Explicit schemas" paragraph says the same).
- `tools/base.py` `_serialize_to_jsonable`: model returns are serialized by a full
  JSON round-trip, so all declared fields (nulls included) would appear — the current
  per-call key omission could not be reproduced through a model return; and model returns
  make FastMCP generate the content blocks (`_convert_to_content`), losing the crafted
  summary and, for `get_ocr_result`, the raw-text second block.
- `mcp_service_kit/validation.py`: success results of any tool with a non-None
  `output_schema` (explicit ones included) are validated; error results, legacy tools,
  task acknowledgements and the reserved dynamic-mode tools pass through untouched.

## D3 · Reply-model mechanics

- Each model declares every field its reply can carry, with `Field(description=…)`
  (descriptions are part of what a deterministic consumer reads); enums reuse
  `JobState`/`Step` values; `message: str` is always required and first in text terms.
- Builders pass exactly the fields the current branch sets;
  `model.model_dump(mode="json", exclude_unset=True)` reproduces today's key set
  (present nulls stay present because they were explicitly passed; absent keys stay
  absent because never set).
- Schema side: never-passed optional fields are non-required in
  `model_json_schema()`; always-passed fields (`message`, `job_id`, …) are required;
  always-present-nullable fields (`text`, `next_first_page`) declare
  `X | None` and are required. R6's parity test compares fixtures recorded before the
  change against after, both engines.
- `job_summary()` and `flagged_lines()` take the model instead of the dict, so prose and
  structured content come from one instance (issue: "derive text and structured
  representations from canonical data").

## D4 · Error code list (initial; frozen in docs/tool-contracts.md)

| code | when |
| --- | --- |
| `unknown_job` | no job with the id (may have expired) |
| `unknown_upload` | upload_id unknown or expired |
| `queue_full` | the queue holds its limit |
| `needs_http` / `needs_stdio` | upload tools on stdio; `input_path`/`output_path` on HTTP |
| `local_paths_disabled` | a path parameter given with local paths off |
| `upload_link_busy` / `upload_link_open` | files still arriving when a job starts |
| `invalid_arguments` | disallowed combinations (e.g. `output_path` + page range) |
| `engine_option` | an option the server's engine rejects (e.g. `lang` on Docling) |
| `engine_unavailable` | engine fails to load / worker died |

Mapping stays in `results.tool_errors` + explicit returns at today's raise sites;
unmapped exceptions keep the text-only `<tool> failed (<Class>)` shape. `details`
carries only caller-safe data (ids, limits), never paths (R22/D11 discipline).

## D5 · Test plan shape

- `tests/test_contract.py`: fixture matrix {paddle, docling fake engines} × {stdio
  in-process, stdio subprocess, HTTP process} × {eager, dynamic}; per tool: exact-name
  search finds it first (kit ADR-0001), entry equals eager `tools/list` dict, call
  (direct/proxied) result validated against the advertised schema with `jsonschema`.
- Edge fixtures: empty page (no lines / no blocks), unreadable+truncated pages, JSON job
  (schema URI, cut JSON reply with `next_first_page`), over-limit range, artifact
  present, write-to-file reply, expired job, cancelled job, failed job with engine error,
  `files: []` upload status.
- Failure parity: for each D4 code, direct and proxied results carry equal `isError` and
  equal `error.code`; unknown tool name fails on both paths; a deliberately broken-typed
  tool in a throwaway kit server demonstrates the `output_validation_failed` shape our
  docs reference.
- Auth: HTTP without bearer → unchanged rejection; stdio trust unchanged (existing
  HTTP-auth tests extended to run in both discovery modes).
- R10 gate: full suite under `MCP_TOOL_DISCOVERY=eager` before schemas land (phase 01).

## D6 · Docs placement

`docs/tool-contracts.md`: per-tool sections (purpose, input summary, full reply table,
representative payload, engine differences), an Errors section (semantics + code table +
no-blind-retry note for `output_validation_failed`), Document JSON section (envelope vs
`scanscribe://schemas/document-v1.json`, inline vs artifact consumption), and Migration
(0.3→0.4 kit behavior changes, additive wire changes, rollback expectations).
`README.md` and `docs/ARCHITECTURE.md` gain short pointers; `docs/decision-log.md`
records the adopted decisions per repo rules.
