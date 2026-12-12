# Design Review 02 · Codebase Fit — Discoverable, typed MCP tool contracts (re-check round)

Reviewer role: codebase fit (read-only). Scope: plan.md, phases 01–03, notes.md, all ADRs,
AGENTS.md/CLAUDE.md, checked against this repo's `main`. No repository file edited except this
report (written under `/tmp/kilo/`). This is round 2: I re-checked the revised claims (notes.md#audit,
notes.md#d4, `tests/conftest.py`, phase-task feasibility) and looked for inaccuracies a first pass
could miss. I did not re-litigate the settled decisions (evidence-in-notes, shared reply-model,
explicit `output_schema=`, typed-exception/returned-error-result error codes, merged `get_ocr_result`
model, removed `engine_unavailable`).

Installed state re-confirmed: `mcp-service-kit` **0.3.0**, `fastmcp` **4.2.4**, python **3.12**
(`pyproject.toml:11` pins the kit tag; `uv run` prints the versions). Kit 0.3.0 ships dynamic/eager
discovery (`BaseServerConfig` field `tool_discovery`, default `dynamic`; `search_tools`/`call_tool`/
`get_instructions` in `discovery.py`) but **no `validation.py` / `OutputValidationMiddleware`** — the
validator is genuinely new in 0.4.0, so D1/D2's "checked against the v0.4.0 tag, not an install"
provenance caveat is correct and unavoidable here.

## Verdict

No Blockers. The revisions correctly fixed round-1's M1–M4 and N1–N5 (see "Revisions verified"). The
revised code claims I was asked to re-check are accurate. Three discovery-mode issues remain that make
the eager half of the plan's testing non-executable as written (1 residual stale note, 2 feasibility
gaps), plus a few nits.

---

## Major

### M-A · `notes.md#d5` still says the R10 gate runs the "full suite under `MCP_TOOL_DISCOVERY=eager`"
- Where: notes.md line 156 ("R10 gate: full suite under `MCP_TOOL_DISCOVERY=eager` before schemas land"),
  versus the corrected R10 (plan.md:145 "discovery forced eager through the harness's own config (never
  the stripped env)") and phase-01 task 2.1 (line 32–36 "Never force it via the environment —
  `tests/conftest.py` deletes `MCP_*` before each test").
- What is wrong: round-1 M3 flagged exactly this and the fix landed in R10 and task 2.1, but **was not
  propagated to notes.md#d5**. D5 is the "test plan shape" that phase-02 task 4.1 cites for the same
  mechanism ("selected through harness config, not the environment (D5, R9)"), so an implementer reading
  D5 gets both the corrected instruction (line 140–142) and its contradiction (line 156). Following the
  env route is self-defeating: `tests/conftest.py`'s autouse `clean_env` deletes every `MCP_*`
  (`conftest.py:18-20`) before `AppConfig` is built, so the "eager" run is stripped back to the kit's
  dynamic default — the false green R10 exists to avoid.
- Evidence: notes.md:156 vs plan.md:145, phases/01:32-36; `tests/conftest.py:15-20`.
- Fix: delete/rewrite line 156 to the config mechanism, or have `clean_env` deliberately preserve
  `MCP_TOOL_DISCOVERY` for an opt-in eager run (then R10's "never the env" wording must be relaxed to
  match).

### M-B · `--tool-discovery` does not work for the subprocess cells the plan assigns it to
- Where: phase-01 task 2.1 (line 33–34 "`--tool-discovery eager` for the subprocess cells") and
  notes.md#d5 line 141 ("`--tool-discovery` for the subprocess cells").
- What is wrong: the two test subprocess launchers select discovery **only from their process
  environment**, not from any CLI flag. `tests/http_launcher.py:30-33` and
  `tests/stdio_launcher.py:26-29` build `AppConfig()` (env-driven) and call
  `ScanscribeMCPServer(config.server, service).run()` directly — they bypass `create_main_with_modes`,
  which is where the kit's `--tool-discovery` argparse option lives (it appears on the production
  `scanscribe-mcp` CLI, not on `run()`). So passing `--tool-discovery eager` to `python -m
  tests.http_launcher …` is silently ignored (those launchers only parse `--hang-on-page` /
  `--print-before-start`); the eager subprocess cells would run **dynamic**. The working lever for the
  subprocess cells is `MCP_TOOL_DISCOVERY` in the launcher env (which `http_helpers.http_process`
  controls at `http_helpers.py:174-183` and which `clean_env` does **not** strip, since `clean_env`
  runs in the pytest process, not the child) — but the plan explicitly forbids the environment. The
  plan's own rule ("never through the environment") plus its chosen subprocess mechanism are therefore
  mutually unsatisfiable as written.
- Evidence: `tests/http_launcher.py:23-33`, `tests/stdio_launcher.py:22-29`; `tests/http_helpers.py:174-183`;
  `README.md:114` shows `--tool-discovery` as a property of the production CLI only.
- Fix: either thread discovery through the launcher env (and correct the "never the environment" rule to
  scope it to the in-process cells), or extend both launchers to parse `--tool-discovery`.

### M-C · "Whole suite in eager through the harness config" has no mechanism for the in-process cells
- Where: R10 (plan.md:145), phase-01 task 2.1 (line 32 "`BaseServerConfig(tool_discovery="eager")`
  in-process"), and "the whole suite" scope.
- What is wrong: the corrected instruction says force eager via config, but the existing in-process
  harnesses do not pass a server config at all — `service_helpers.stdio_client` builds
  `AppConfig(ocr=ScanscribeMcpConfig(**ocr))` with the default `BaseServerConfig` (dynamic)
  (`service_helpers.py:97`), and `http_helpers.http_config` builds `BaseServerConfig(transport=…,
  auth_enabled=…)` with no `tool_discovery` (`http_helpers.py:41-44`). `grep` confirms **no test
  anywhere** references `tool_discovery`/`eager`. Forcing the *entire* existing suite into eager "through
  the harness config" therefore needs discovery threaded through every helper (and the many direct
  `AppConfig(...)` call sites) or a `conftest`-level toggle that survives `clean_env` — none of which the
  plan names. As written the eager pre-check (R10) and the eager side of the phase-02 contract matrix
  (task 4.1) cannot actually be run for the in-process suite.
- Evidence: `service_helpers.py:97`, `http_helpers.py:41-44`; repo-wide grep for
  `tool_discovery`/`--tool-discovery` in `tests/` is empty; `conftest.py:15-20`.
- This is the same root as M-A/M-B (the "config, not env" instruction lacks a working path) but is a
  distinct gap from the stale note and the subprocess flag, so it is listed separately.

---

## Nit

- **N-a** — notes.md#d4 code table gives `upload_link_open` the "when" "files still arriving when a job
  starts", but `open` maps to "no file uploaded yet" (`ocr_service.py:526`); "files still arriving" is
  `busy` (`:521`). The shared row under-describes `open`.
- **N-b** — notes.md#d4 mechanism lists new exception categories "bad input spec" and "option
  combination", but the code table has no matching codes; those cases fold into `invalid_arguments` /
  `engine_option`. Categories and codes do not line up 1:1.
- **N-c** — notes.md#d4 `needs_stdio` has no site whose message points at stdio: on HTTP,
  `check_local_paths` redirects the caller to the download URL / upload links (`ocr_service.py:480-490`),
  i.e. toward the HTTP flow; assigning `needs_stdio` (to output_path-on-HTTP) is defensible but the
  table's mapping is loose against the code's own wording.
- **N-d** — phase-03 task 1.1 frames the example only against the kit's `contract_client.py`; the repo
  already ships three in-house demo clients (`docs/demos/*/check_client.py`, `check_json.py`) plus
  `make_pdf.py`/`make_pages.py` generators — the house pattern (including book-text scrubbing) the new
  client should mirror.
- **N-e** — phase-03 task 3.1 runs a real Paddle/Docling job and "records the run"; per AGENTS.md the
  record must use generated/synthetic inputs so no book/OCR text lands in the demo README. The plan
  doesn't state that guard.

---

## Revisions verified (re-check mandate)

The round-1 findings are correctly resolved and the revised claims are accurate:

- **notes.md#audit field-presence** matches the code: engine group + optionals in
  `job_fields` (`results.py:45-67`); `page_images`/`files` set in
  `start_ocr_job` (`features/start_ocr_job/tool.py:82,90`); `cancel_requested` added in
  `cancel_ocr_job` (`:34`); `get_ocr_result` read shape (`tool.py:98-118`, nullable
  `next_first_page`/`text`, `chars` only whole-request at `:120`, `document`/`url` at `:112-114`) and
  write shape (`:82-89`); `check_upload` / `create_upload_link` always-present fields
  (`check_upload/tool.py:80-87`, `create_upload_link/tool.py:61-67`).
- **Input-kind enumeration** is now complete and correct: `folder`/`file` (`ocr_service.py:506-507`),
  `pdf`/`zip`/`images` from `PDF, ZIP, IMAGES = "pdf","zip","images"` (`uploads.py:367`), with
  `images` reached via `_planned_input`/`plan.kind` (`ocr_service.py:582`). Phase-02 task 2.1 pins the
  same five. (round-1 M4 fixed.)
- **Error-raising sites**: `tool_errors` maps `ValueError`→`ToolError(str)` and everything else to
  `"<tool> failed (<Class>)"` (`results.py:31-35`); direct `ToolError` raisers are `check_upload`
  (`:41,47`), `create_upload_link` (`:37`) and `get_ocr_result` output_path+page-range (`:67`).
  The audit now lists all three. (round-1 N2 fixed.)
- **notes.md#d4 typed-exception mapping sites** all exist as branchable plain `ValueError`s / typed
  exceptions: `engine_option` (`ocr_service.py:442,446,453`), `invalid_arguments` (`:368`;
  `get_ocr_result` `:67`), `needs_http` (`:378`), `local_paths_disabled` (`:491`), `unknown_upload`
  (`:516`), `unknown document` (`:545`), link busy/open (`:521`/`:526`), `queue_full`
  (`QueueFullError`, `jobs.py:148`), `unknown_job` (`UnknownJobError`, `jobs.py:295`). "Existing:
  `QueueFullError`, `UnknownJobError`" is accurate.
- **`tests/conftest.py` env handling** is as the plan now describes: autouse `clean_env` deletes every
  `SCANSCRIBE_MCP_*`/`MCP_*` (`conftest.py:18-20`). `get_ocr_job`'s `job.state == "succeeded"` string
  comparison exists and is the only one (`features/get_ocr_job/tool.py:49`); the rest already use
  `is JobState.*`.
- **`get_ocr_result` merged model** is now explicitly a single all-optional model (D3, audit's two
  rows) — the settled design; no new issue.

## Reuse

D5's harnesses exist and are reusable as claimed: in-process `fastmcp.Client` over
`server.create_mcp_app()` (`service_helpers.py:92-104`), the stdio subprocess launcher
(`tests/stdio_launcher.py`), the HTTP process launcher + ASGI client (`http_helpers.http_process`,
`http_server`, `http_launcher.py`), and fake paddle/docling engine factories (`tests/fakes.py`) → R9's
engine-free CI is satisfiable with no new harness. `jsonschema` is already a dev dependency and already
used the way R2 needs it (`tests/test_json.py:74` `Draft202012Validator(...).validate`). The repo never
overrides `create_mcp_app()`, so the 0.4.0 `OutputValidationMiddleware` flows in through the same call
the tests use — D1's "no API break" is credible. Reuse gap: the new demo client should mirror the
existing `docs/demos/*/check_client.py` house pattern (N-d).

## Project rules (AGENTS.md / CLAUDE.md)

Honored: engine-free CI via fakes; over stdio nothing prints to stdout; no server paths in replies
(R5/R22; D4 "details carry only ids/limits"); HTTP boundaries untouched (R8 ↔ ADR-0002); the D1 cache
migration is a genuine no-op — `grep` over `src/` shows no `mcp_service_kit.cache` import, no
`create_mcp_app` override, no middleware. `AGENTS.md`'s "verify against installed source" is met for
FastMCP 4.2.4 but not yet for the 0.4 validator (correctly caveated, not a defect). One rule to watch:
AGENTS.md's book-material ban applies to the phase-03 live demo record (N-e).

## ADRs

None contradicted (README table all `accepted`, no `supersedes`), and the plan says so under Non-goals /
Links. ADR-0004: new `models.py` is MCP-free data; typed builders/`results.py` serialize; error mapping
stays in the tool layer, and D4's typed `ValueError` subclasses keep `ocr_service`/`jobs`/`uploads`
MCP-free — compatible. ADR-0007: R7/Non-goals keep the served `document-v1.json` separate from the reply
envelope (the reply treats `text` as opaque and only names the resource URI). ADR-0002: R8 preserves the
HTTP security model. Decision-log #12 (kept dynamic as default; `MCP_TOOL_DISCOVERY` is the documented
eager escape hatch) is consistent with keeping the dynamic default and testing eager in CI — the tension
is only in how the test harness selects eager (M-A/B/C).

## Tasks / testability

Requirement→phase coverage and order build: 01 (R10 pin + validator proof + migration) → 02 (R1,R2,R3,R5,R6,R8,R9
models/builders/declared schemas/error codes/contract matrix) → 03 (R4,R7 example/docs/live). Every phase's
`delivers` is addressed by its tasks; scenarios are otherwise testable (fixtures include the write reply and
artifact, so the merged-model validation is exercised in CI). The one real testability defect is the
discovery-mode selection described in M-A/M-B/M-C: as written, the eager mode is not actually reached by
the eager cells, so the eager side of R10 and of the phase-02 matrix (task 4.1's "whole suite in both
modes with schemas live") is not genuinely gated until the mechanism is fixed.
