# Tool contracts

What a program — not a model — can rely on when it discovers, calls and validates this server's six
tools. Every tool here is **typed**: it advertises an object `outputSchema` derived from a reply
model, and the kit validates its plain successful results against it before sending. Text blocks are
for humans and models; a deterministic client reads only `structuredContent` and `isError`, never
prose. The example that exercises all of this with no LLM is
[`docs/demos/2026-12-11-typed-contract-client/check_client.py`](demos/2026-12-11-typed-contract-client/check_client.py).
The underlying behavior is mcp-service-kit's [tool contract](https://github.com/geosp/mcp-service-kit);
this page records what *this* server commits to.

The reply tables below are generated from each reply model's `model_json_schema()` and guarded by
`tests/test_docs.py` (nothing is hand-typed): `src/scanscribe_mcp/models.py` is the single source of
truth for every field, type and description.

## Consuming a tool

A client finds a tool by its exact name and calls it the way the server's discovery mode exposes it:

- **Eager mode** (`MCP_TOOL_DISCOVERY=eager`, `--tool-discovery eager`) advertises all six tools in
  `tools/list`; call a tool by its own name (a **direct call**).
- **Dynamic mode** (the default) hides the catalog behind `search_tools` and `call_tool`; find the
  tool by exact name through `search_tools` (the kit returns an exactly named tool first) and reach
  it through `call_tool` with `{name, arguments}` (a **proxied call**).

A proxied call returns the same `content`, `structuredContent` and `isError` as a direct call. Read
the tool's advertised `outputSchema` from wherever its mode exposes it. Validate a result's
`structuredContent` **only when `isError` is false** — an error result's payload is the error
envelope, never the success schema. Branch on failures by `isError` then `error.code`, never by text.

`outputSchema` is the reply model's `model_json_schema()`, so it names every field, type and
description in the tables below, and declares `additionalProperties: false`: a reply that grows a
field the model never had fails validation.

## `start_ocr_job`

Starts OCR of one input as a background job and returns its `job_id` at once. Pass exactly one of
`input_path` (local stdio server), `upload_id` or `document` (HTTP server). Reply model `JobReply`.

<!-- generated:JobReply:start -->
| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `job_id` | `string` | yes | The id the job was created with. |
| `state` | `JobState` | yes | The job's state. |
| `input` | `enum(folder, file, pdf, zip, images)` | yes | The kind of input the job reads. |
| `dpi` | `integer` | yes | Resolution the job renders PDF pages at. |
| `engine` | `const(docling) \| null` | no | The job's engine: only set on a Docling job, always `docling`. |
| `format` | `enum(text, markdown, json) \| null` | no | Result format of a Docling job: text, markdown or json. |
| `lang` | `string \| null` | no | OCR language of a Paddle job. |
| `columns` | `integer \| null` | no | Text columns per page of a Paddle job. |
| `truncated_pages` | `array of integer \| null` | no | A succeeded Docling job's pages cut off at the model's output limit. |
| `unreadable_pages` | `array of integer \| null` | no | A succeeded Docling job's pages the model's output couldn't be read for. |
| `step` | `Step \| null` | no | What a running job is doing, in this order. |
| `page` | `integer \| null` | no | The page a running job is on (1-based). |
| `total` | `integer \| null` | no | The job's total number of pages, once known. |
| `page_seconds` | `number \| null` | no | Seconds a running job has spent on the current page. |
| `device` | `string \| null` | no | The device the engine runs on, once loaded. |
| `error` | `string \| null` | no | Why a failed or expired job ended. |
| `queued_seconds` | `number \| null` | no | Seconds a queued job has waited in the queue. |
| `run_seconds` | `number \| null` | no | Seconds a started job has run, or ran before it ended. |
| `page_images` | `integer \| null` | no | The number of page images the input has, when a start reply knows it. |
| `files` | `array of string \| null` | no | The names of the uploaded files a started job took. |
| `cancel_requested` | `boolean \| null` | no | Whether cancel_ocr_job changed anything: False for a finished job. |
| `message` | `string` | yes | The human-readable summary, the first text block mirrored into the reply. |
<!-- generated:JobReply:end -->

A start reply always carries `job_id`, `state` (`queued`), `input` and `dpi`. The engine options
differ by engine: a **Docling** job adds `engine` and `format`, a **Paddle** job adds `lang` and
`columns` (Docling reads columns itself and takes no language). A start from a folder or an image/zip
upload adds `page_images`; a start that took uploaded files adds `files`.

```json
{
  "job_id": "4c0f…",
  "state": "queued",
  "input": "images",
  "dpi": 200,
  "lang": "en",
  "columns": 1,
  "page_images": 3,
  "files": ["p01.png", "p02.png", "p03.png"],
  "message": "Job 4c0f… is queued (lang en, dpi 200, columns 1).\nIt took 3 uploaded file(s): p01.png, p02.png, p03.png.\nFollow it with get_ocr_job(job_id='4c0f…', wait_s=60)."
}
```

## `get_ocr_job`

Reports a job's state, and for a running job its step, page, total, seconds on the current page and
device. Takes `job_id` and `wait_s` (0–60, returns as soon as the job ends or after the wait). Reply
model `JobReply` (the same table above; the reply omits `page_images` and `files`, which only a start
reply sets).

States are the `JobState` enum: `queued`, `running`, `succeeded`, `failed`, `cancelled`, `expired`.
Steps of a running job, in order, are the `Step` enum: `checking pages`, `loading engine`,
`recognizing`. A succeeded Docling job adds `truncated_pages` and `unreadable_pages`; a failed or
expired job carries `error`.

```json
{
  "job_id": "4c0f…",
  "state": "running",
  "input": "images",
  "dpi": 200,
  "lang": "en",
  "columns": 1,
  "step": "recognizing",
  "page": 2,
  "total": 3,
  "page_seconds": 1.4,
  "device": "gpu:0",
  "run_seconds": 6.2,
  "message": "Job 4c0f…: running, recognizing, page 2 of 3, 1.4 s on this page, on gpu:0"
}
```

## `cancel_ocr_job`

Cancels a queued job at once, and a running job before its next page (on Docling, after the batch
being read). Takes `job_id`. Reply model `JobReply` with `cancel_requested` always set: `false`
means the job had already finished and nothing changed.

## `get_ocr_result`

The text, Markdown or JSON of a succeeded job, with Docling's flagged pages. Takes `job_id`, optional
`first_page`/`last_page`, and `output_path` (local stdio only, to write the whole text to a file). One
model, `OcrResultReply`, covers its **two success shapes** — a read reply and a write reply — so the
branch-specific fields are all optional and each description names the branch that sets it:

- **Read** (no `output_path`) sets `first_page`, `last_page`, `next_first_page`, `inline` and `text`
  (plus the conditionals); **`output_path` is absent**.
- **Write** (`output_path`, stdio) sets `output_path` and `chars`; the read range and text keys are
  absent.

<!-- generated:OcrResultReply:start -->
| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `job_id` | `string` | yes | The succeeded job the text comes from. |
| `pages` | `integer` | yes | The job's total number of pages. |
| `first_page` | `integer \| null` | no | Read: the first page returned, or null when no text fits. |
| `last_page` | `integer \| null` | no | Read: the last page returned, or null when no text fits. |
| `next_first_page` | `integer \| null` | no | Read: the page to ask for to continue a cut result, else null. |
| `inline` | `boolean \| null` | no | Read: whether the text is returned inline in this reply. |
| `text` | `string \| null` | no | Read: the page-marked text inline, or null over the inline limit. |
| `chars` | `integer \| null` | no | Characters returned (whole: the full length); write: the length written. |
| `schema` | `string \| null` | no | A JSON job: the MCP resource URI of its schema. |
| `truncated_pages` | `array of integer \| null` | no | A succeeded Docling job's pages cut off at the model's output limit. |
| `unreadable_pages` | `array of integer \| null` | no | A succeeded Docling job's pages the model's output couldn't be read for. |
| `document` | `string \| null` | no | Read over HTTP: the id of the stored whole-text document. |
| `url` | `string \| null` | no | Read over HTTP: the download URL of the stored whole-text document. |
| `output_path` | `string \| null` | no | Write (stdio): the file the whole text was written to. |
| `message` | `string` | yes | The human-readable summary, the first text block mirrored into the reply. |
<!-- generated:OcrResultReply:end -->

Because one schema covers both shapes it cannot forbid a wrong-branch key set; the contract tests
assert each reply's present-key set against its branch's rule. `text` and `next_first_page` are always
present but nullable: `text` is null when the whole result is over `SCANSCRIBE_MCP_MAX_INLINE_CHARS`,
and `next_first_page` names the page to ask for next when a result was cut at a page boundary. Over
HTTP the reply also carries `document` and `url` for the stored whole text.

```json
{
  "job_id": "4c0f…",
  "pages": 3,
  "first_page": 1,
  "last_page": 3,
  "next_first_page": null,
  "inline": true,
  "text": "--- Page 1 ---\n…",
  "chars": 812,
  "document": "9a1b…",
  "url": "http://localhost:8302/documents/9a1b…/ocr-4c0f….txt",
  "message": "Job 4c0f…: 3 pages, 812 characters.\nDownload the whole text: http://localhost:8302/documents/9a1b…/ocr-4c0f….txt (document id 9a1b…)."
}
```

## `create_upload_link`

HTTP only. A short-lived, upload-only link and the `upload_id` that manages it. Takes optional
`max_files`. Model `UploadLinkReply`.

<!-- generated:UploadLinkReply:start -->
| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `upload_url` | `string` | yes | The upload-only URL to POST the pages to (a browser form or curl). |
| `upload_id` | `string` | yes | The non-secret handle that lists what arrived and starts a job. |
| `expires_in_s` | `number` | yes | Seconds the link accepts new uploads. |
| `max_files` | `integer` | yes | How many files the link accepts. |
| `max_bytes` | `integer` | yes | How many bytes the link's files may hold in all. |
| `message` | `string` | yes | The human-readable summary, the first text block mirrored into the reply. |
<!-- generated:UploadLinkReply:end -->

The upload link is the only credential an upload needs; the bearer token guards `/mcp`, never the
link. Use `upload_url` to POST the files (browser form or `curl -F file=@…`), then
`start_ocr_job(upload_id=…)`.

## `check_upload`

HTTP only. Lists the files uploaded through a link and whether more can arrive. Takes `upload_id` and
`wait_s` (0–60). Model `UploadStatusReply`, whose `files` items are `UploadedFile`.

<!-- generated:UploadStatusReply:start -->
| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `upload_id` | `string` | yes | The link's upload_id. |
| `files` | `array of UploadedFile` | yes | The files uploaded so far, in arrival order; empty before any arrives. |
| `in_progress` | `integer` | yes | Upload requests the link is still answering; no job starts while one is open. |
| `remaining` | `integer` | yes | Files the link still takes; 0 once closed or expired. |
| `expired` | `boolean` | yes | Whether the link is past its upload window. |
| `closed` | `boolean` | yes | Whether a job has taken the link's files, so it takes no more. |
| `message` | `string` | yes | The human-readable summary, the first text block mirrored into the reply. |
<!-- generated:UploadStatusReply:end -->

<!-- generated:UploadedFile:start -->
| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `id` | `string` | yes | The stored document id of the file. |
| `filename` | `string` | yes | The file's stored name. |
| `size` | `integer` | yes | The file's size in bytes. |
<!-- generated:UploadedFile:end -->

## Errors

A failure of any kind inside a tool call reaches the client as `isError: true`, never as a success.
Branch on `isError`, then on `structuredContent.error.code` when present. FastMCP's own failures —
an unknown tool, invalid arguments, a raised exception — are **text-only** (a text block, no
`structuredContent`), and the text differs between the direct and proxied paths, so it is not part of
the contract and must not be parsed.

A branchable caller-facing failure carries an error envelope inside the error result's
`structuredContent`:

```json
{
  "isError": true,
  "content": [{ "type": "text", "text": "<the message>" }],
  "structuredContent": { "error": { "code": "unknown_job", "message": "…", "details": { "…": "…" } } }
}
```

`details` carries only caller-safe data (ids, limits), never server paths, and may be omitted.

> **Interop caveat.** The MCP specification defines `structuredContent` only for *successful* results
> and permits a client to ignore it on an error result. This server *sends* the envelope in
> `structuredContent` beside `isError: true` (the kit recommends this shape), but a strict client may
> not read `structuredContent` on an error. Always gate on `isError` first, then read `error.code`
> when it is there; never rely on the client's structured-content parsing reaching an error result.

### The error codes

Codes are added, never removed, and none is parsed from text. This set is the one the server emits and
`tests/test_errors.py` pins.

<!-- generated:error-codes:start -->
| Code | When |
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
| `open_links_exceeded` | the server already holds its limit of open upload links (`details: {max_links}`) |
| `invalid_arguments` | disallowed combinations and out-of-range page ranges (e.g. `output_path` + page range) |
| `engine_option` | an option the server's engine rejects (e.g. `lang` on Docling) |
<!-- generated:error-codes:end -->

Engine and worker failures are **not** codes: they end the job (`state: failed`, error text on a
successful `get_ocr_job` reply), where clients branch on `state`, not on a tool error.

### The kit's own failure: `output_validation_failed`, and never retry blindly

The kit validates a typed tool's successful `structuredContent` against its own `outputSchema` before
sending. A result that breaks the schema is replaced by an error result:

```json
{
  "isError": true,
  "content": [{ "type": "text", "text": "Tool 'start_ocr_job' returned structured content that breaks its outputSchema at $.…: …" }],
  "structuredContent": {
    "error": {
      "code": "output_validation_failed",
      "message": "…",
      "details": { "structured_content": { "job_id": "4c0f…", "…": "…" } }
    }
  }
}
```

**The tool already ran.** Validation happens after the tool body, so a `start_ocr_job` that fails this
way already created its job. Do **not** retry blindly — that would start a second job. Take the
already-created `job_id` from `error.details.structured_content.job_id` and keep following the job,
then report the provider's bug. `check_client.py` demonstrates this reconciliation.

## Document JSON and the envelope

`format=json` returns one document `{schema_version, engine, model_revision, pages}`, written by
scanscribe's own `export_document`. Two schema-shaped things are easy to confuse:

- **The tool result's `structuredContent`** is the `get_ocr_result` reply model above — page counts,
  the inline text, flags, and where the document is. It is a *reply*, not the document.
- **The document JSON itself** (the whole-page structure: `pages`, each page's `blocks` with `kind`,
  `order`, `text`, `level`, `rows`, `bbox`) is governed by the **served resource**
  `scanscribe://schemas/document-v1.json` (JSON Schema 2020-12), which the Docling server serves and
  which `get_ocr_result` names in its `schema` field on a JSON job (ADR-0007). That schema is this
  server's to own; the reply schema above is separate.

Consume the document through **either** path, and validate it against the served schema (not the reply
schema), without interpreting display text:

- **Inline text**: on a JSON result that fits, the document is the reply's `text` field; validate
  `json.loads(result["text"])` against `scanscribe://schemas/document-v1.json`. A whole JSON result
  over `SCANSCRIBE_MCP_MAX_INLINE_CHARS` comes back cut after the last page that fits, as one document
  holding the pages returned, with `next_first_page` set.
- **Artifact**: over HTTP the whole text is stored and the reply carries `document` and `url`;
  `GET url` (no bearer token needed — a download URL is itself the shared secret) returns the same
  document as `application/json`, downloadable as an attachment. Validate the downloaded bytes against
  the same served schema.

`model_revision` and the block `kind` enumeration are part of the document schema, not the reply
schema; they change only with that resource's version.

## Migration 0.3 → 0.4

The kit's v0.4.0 upgrade changes two client-visible things, both intended, and this server adopted
them (the pre-check ran the whole suite in eager mode before any schema landed — see
[plan R10](plans/2026-12-11-typed-tool-contracts/plan.md)):

1. **Malformed typed output is now an error.** Before, a success that broke its own `outputSchema`
   could arrive as a success; now it arrives as `output_validation_failed`. Before schemas were added
   here no tool had a schema, so the upgrade itself was behavior-neutral; with schemas live, any reply
   that drifts from its model fails as `output_validation_failed` rather than reaching a client.
2. **Response caches filled under 0.3 would bypass validation.** This server uses **no** kit response
   cache (verified in `src/`), so there was nothing to flush.

This plan's own wire change is **additive but breaking** for strict clients: the tools now advertise an
`outputSchema`, and error results may carry `structuredContent.error`. `isError` and the text content
stay as before. A client built against the pre-change server keeps working (extra fields and a missing
`outputSchema` are tolerated); a strict client that starts validating the new schemas may newly reject a
shape it previously accepted silently — that is the intended tightening.

### Rollback

Rollback is to re-pin `mcp-service-kit` v0.3.0 (the `fastmcp` cap can stay — 0.3.0 accepts the same
window), revert the schema-declaring commits, and annotate the decision-log entries. After rollback
clients must tolerate a **missing** `outputSchema` and a **missing** `error.code`: the reserved
discovery tools stay, but server-side validation and exact-name-first search are gone, and a client
that began relying on `error.code == "output_validation_failed"` must fall back to `isError` plus text.
No stored-state migration: the document store, uploads and jobs are untouched.
