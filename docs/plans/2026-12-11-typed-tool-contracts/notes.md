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
| `start_ocr_job` | `job_id`, `state`(queued), `input`, engine group — docling: `engine`, `format`, `dpi`; paddle: `lang`, `dpi`, `columns`; `message` | `page_images` (input is a folder or an image/zip upload, count known), `files` (took uploaded files) | summary |
| `get_ocr_job` | as `start_ocr_job` minus `page_images`/`files` | `truncated_pages`+`unreadable_pages` (docling + succeeded), `step`(3-enum) while running, `page`, `total`, `page_seconds` (running with page), `device`, `error` (failed/expired), `queued_seconds` (queued), `run_seconds` (started) | summary |
| `cancel_ocr_job` | as `get_ocr_job` + `cancel_requested` (bool) | same optionals | summary |
| `get_ocr_result` (read) | `job_id`, `pages`, `first_page`, `last_page`, `next_first_page` (nullable, always present), `inline`, `text` (nullable, always present), `message` | `schema` (json jobs, the resource URI), flagged pages (docling succeeded), `chars` (whole-request), `document`+`url` (HTTP whole-text artifact) | summary; whole/range result also returns the raw OCR text as a second block |
| `get_ocr_result` (write, stdio) | `job_id`, `output_path`, `pages`, `chars`, `message` | `schema`, flagged pages | summary |
| `create_upload_link` | `upload_url`, `upload_id`, `expires_in_s`, `max_files`, `max_bytes`, `message` | — | summary (link + curl usage) |
| `check_upload` | `upload_id`, `files` (items `{id, filename, size}`; may be `[]`), `in_progress`, `remaining`, `expired`, `closed`, `message` | — | summary |

`get_ocr_result`'s read and write replies are one tool with two success shapes: one
shared model, all branch-specific fields optional, each description naming its branch
(plan D3). Three tools build their structured dicts inline in `tool.py` today
(`get_ocr_result`, `check_upload`, `create_upload_link`); phase 02 moves them onto the
models (task 1.2).

Errors today: `results.tool_errors` maps caller-facing `ValueError` to `ToolError(text)`
and everything else to `<tool> failed (<Class>)` (R22: text never holds server paths);
`check_upload`, `create_upload_link` and `get_ocr_result` (output_path + page-range
combination) also raise `ToolError` directly. All reach clients as `isError: true`,
text-only.

Input `kind` values seen in `ocr_service.py` and `uploads.py`: `folder`, `file`, `pdf`,
`zip`, `images` (`uploads.py:367`, reached through `_planned_input` for image uploads) —
the phase-02 model pins this enumeration. States (`queued`, `running`, `succeeded`,
`failed`, `cancelled`, `expired` — `JobState` StrEnum) and steps (`checking pages`,
`loading engine`, `recognizing` — `Step` StrEnum) enumerate exactly today; reply models
reuse them, and `get_ocr_job`'s string comparison `job.state == "succeeded"` becomes an
enum comparison in task 1.2. The `engine` reply field is set only on Docling jobs, so it
stays optional in the model.

## Validator behavior observed on our own server (task 01/3.1)

A throwaway kit-built server with one deliberately broken typed tool (`tests/validator_probe.py`)
was run over the in-memory client and a real stdio subprocess, in eager and in dynamic, with
`tests/test_validator_probe.py`. Every case: the success was replaced by `isError: true` whose
`structuredContent.error` was `{"code": "output_validation_failed", "message": …, "details":
{"structured_content": <the rejected payload>}}`.

- **The `error.details` key that carries the original payload is `structured_content`.** R4's
  duplicate-`start_ocr_job` reconciliation and the `docs/tool-contracts.md` Errors section point
  clients at `error.details.structured_content` to recover the value from a rejected call
  instead of retrying blindly.
- The message names the tool and the failing JSON path, never a server path (R22).
- In dynamic mode the tool is hidden behind `search_tools`/`call_tool` but a direct `tools/call`
  still reaches it, so the validator fires; the reserved discovery tools themselves are skipped.

## Migration · no response cache to flush (task 01/2.3)

Kit CONTRACT.md migration step 2 says to clear response caches filled under 0.3. There is
none here: a grep over `src/` finds no `mcp_service_kit.cache` import, no `create_middleware`
override and no `add_middleware` call anywhere (the word "cache" does not appear at all), so
`ScanscribeMCPServer` runs the kit's default `create_middleware()` → no caching middleware.
The only middleware on a server is the kit's own `OutputValidationMiddleware`, added inside
`create_mcp_app()`. `docs/tool-contracts.md`'s Migration section (phase 03) states the 0.4
behavior changes and that this server had no cache to flush.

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
- The validator and 0.4 claims above were checked against the v0.4.0 tag and confirmed live once
  the pin landed: the environment now runs kit 0.4.0, and task 01/3.1's probe
  (`tests/validator_probe.py`, recorded under "Validator behavior observed" above) confirmed the
  validator's actual behavior through this repo's own `create_mcp_app()` wiring.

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
- `get_ocr_result` returns one model with all branch-specific fields optional: the read
  branch sets `first_page`/`last_page`/`next_first_page`/`inline`/`text` (plus the
  conditionals), the write branch sets `output_path`/`pages`/`chars`; each field's
  description names the branch that sets it, and R2 validates both shapes. Because the
  merged schema cannot forbid a wrong-branch key set, the contract tests also assert each
  reply's present-key set equals its branch's rule (R2's third scenario) — the guard the
  single-shape models get for free from their required fields.
- Builder order: construct the model with the data fields, derive the summary lines from
  them (`job_summary`, `flagged_lines` take the model), then set `message` on the same
  instance and serialize — text and structure can never disagree. `get_ocr_result`'s
  raw-OCR second text block is passed to the serializer separately, exactly as `reply()`
  does today.
- `job_summary()` and `flagged_lines()` take the model instead of the dict, so prose and
  structured content come from one instance (issue: "derive text and structured
  representations from canonical data").

## D4 · Error code list and the typed-exception mechanism (initial; frozen in docs/tool-contracts.md)

Mechanism: `ocr_service`, `jobs` and `uploads` today signal caller-facing failures as bare
`ValueError`s that `tool_errors` collapses to text — distinct codes need distinguishable
exceptions first. Every synchronous, caller-facing failure becomes a `ValueError` subclass
carrying its code string (existing: `QueueFullError`, `UnknownJobError`,
`ServiceStuckError`; new ones for the table below), and `ocr_service`/`jobs`/`uploads`
stay MCP-free (ADR-0004). One shared mapper in `results.py` — a sibling of `tool_errors`,
the single funnel all six tools keep using — catches the mapped classes and builds
`ToolResult(content=<same text>, structured_content={"error": {…}}, is_error=True)`;
there are no per-tool handlers, and a raise cannot carry structured content. `details`
carries only caller-safe data (ids, limits), never paths (R22/D11).

| code | when |
| --- | --- |
| `unknown_job` | no job with the id (may have expired) |
| `unknown_upload` | upload_id or document id unknown or expired |
| `queue_full` | the queue holds its limit |
| `service_stuck` | the worker has already failed its job; a new job is refused admission |
| `job_not_ready` | `get_ocr_result` on a job that has not succeeded (state in the message) |
| `needs_http` | `create_upload_link` or `check_upload` called on a stdio server |
| `local_paths_disabled` | a path parameter (`input_path`, `output_path`) where the server forbids local paths |
| `upload_link_busy` | files are still arriving through the link a job starts from |
| `upload_link_open` | no file has arrived and the link still accepts uploads |
| `open_links_exceeded` | the server already holds its limit of open upload links (`details: {max_links}`) — added in impl-review round 1 |
| `invalid_arguments` | disallowed combinations and out-of-range page ranges (e.g. `output_path` + page range) |
| `engine_option` | an option the server's engine rejects (e.g. `lang` on Docling) |

Not codes: engine load and worker deaths end the *job* (`state: failed`, error text on a
successful `get_ocr_job` reply — `ocr_service.py` worker path), so clients branch there,
not on a tool error. Unmapped exceptions keep the text-only `<tool> failed (<Class>)`
shape.

## D5 · Test plan shape

- `tests/test_contract.py`: fixture matrix {paddle, docling fake engines} × {stdio
  in-process, stdio subprocess, HTTP process} × {eager, dynamic}; discovery is selected
  through a switch the tests add in phase-01 task 2.1 — `tool_discovery` parameters on
  `service_helpers`/`http_helpers` (they build `BaseServerConfig` today without it) and a
  `--tool-discovery` flag parsed by the two test launchers, which call `run()` directly
  and therefore never see the production CLI's flag. The environment is no channel:
  `tests/conftest.py`'s autouse `clean_env` deletes every `MCP_*` variable in the pytest
  process, and the launchers ignore unknown flags. Per tool: exact-name search finds it
  first (kit ADR-0001), entry equals eager `tools/list` dict, call (direct/proxied)
  result validated against the advertised schema with `jsonschema`.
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
- R10 gate: full suite under `pytest --tool-discovery eager` before schemas land (phase 01).
  Not `MCP_TOOL_DISCOVERY=eager`: `conftest.py` deletes `MCP_*` in-process and the launchers see no
  CLI flag, so the environment is not a channel (D5); the harness switch is.
- R10 pre-check result (task 2.2): on a CPU checkout with fake engines, the whole suite is green
  in both modes — `dynamic` (default) and `--tool-discovery eager`, 345 tests each, 2026-12-11 —
  proving the untyped 0.3→0.4 upgrade behavior-neutral before any `outputSchema` lands. The switch
  is guarded on both links: `test_ambient_mode_is_the_configured_option` pins conftest→global
  (`discovery.mode` equals the configured `--tool-discovery` option, so a broken `pytest_configure`
  fails an eager run rather than false-greening as dynamic — mutation-confirmed), and the ambient
  no-flag catalog cases pin global→harness (each harness's catalog equals the run's mode).

## D6 · Docs placement

`docs/tool-contracts.md`: per-tool sections (purpose, input summary, full reply table,
representative payload, engine differences), an Errors section (semantics + code table +
no-blind-retry note for `output_validation_failed`, and the caveat that an error result
here carries `structuredContent` beside `isError` where the MCP spec permits omitting it),
a Document JSON section (envelope vs
`scanscribe://schemas/document-v1.json`, inline vs artifact consumption paths), and
Migration (0.3→0.4 kit behavior changes, additive wire changes, rollback expectations).
The client recipe in the page validates `structuredContent` only when `isError` is false:
an error result's payload is the error envelope, never the success schema.
Reply tables and payload schemas are generated from the models, with a `test_docs.py`
extension failing if the page drifts from `model_json_schema()`.
`README.md` and `docs/ARCHITECTURE.md` gain short pointers; `docs/decision-log.md`
records the adopted decisions per repo rules.
