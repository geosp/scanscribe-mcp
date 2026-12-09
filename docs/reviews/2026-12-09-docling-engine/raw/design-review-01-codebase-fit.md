Design review: docs/plans/2026-12-09-docling-engine (plan.md, phases 01 and 02, notes.md), checked against the code at 153f269. HEAD is 37d40cf, which differs from 153f269 only by the saved review report.

Limit on this review: the environment has only scanscribe 0.2.0 installed (.venv/.../scanscribe-0.2.0.dist-info). So I could not check any claim about v0.3.0 itself: `load_document_engine`, `extract_source`, `export_document`, `DocumentResult`, `PageResult.number`, how `on_page` is called per batch, how the `text` writer numbers pages, or the extras and indexes. Where a finding depends on v0.3.0, it says so.

## Major

**M1. The `licenses` CI job will fail once the `docling` extra lands in uv.lock. The plan says "CI is unchanged" and has no task for this.**
- Where: plan.md › R10 ("CI is unchanged"), › Risks ("CI syncs without extras, so CI time is unchanged"), and phase 01 task 1.1.
- Evidence: in .github/workflows/ci.yml:179-217, `dependency-review-action` checks every dependency in the lock against a licence allow-list, whatever extras CI syncs. The exemptions already list the `nvidia-*-cu12` wheels that come only through the `gpu` extra, and the comment at ci.yml:199-201 says "Review this list when the extras change."
- Why it matters: PyTorch's CUDA 13 wheels (`nvidia-*-cu13`, likely `triton`) and Transformers' dependencies will be new to the lock. `ci-ok` needs `licenses` (ci.yml:222), so the gate turns red.
- Fix: add a task to review the licences of the new dependencies and extend the allow-list. Per the comment at ci.yml:196, record the owner's decision in docs/decision-log.md.

**M2. The plan changes a hard constraint in AGENTS.md without recording or updating it.**
- Where: plan.md › What changes ("A new `docling` extra and a three-extra `conflicts` rule"), › Decision log (empty), and phase 01 task 1.1.
- Evidence: AGENTS.md › Hard constraints: "Install exactly one OCR engine build, through `gpu` and `cpu` extras that pull scanscribe's matching extra." The same file's working rule: "Record changes to constraints, interfaces or acceptance criteria in docs/decision-log.md." docs/decision-log.md has no Docling entry.
- What else the constraint implies: the constraint also says to copy scanscribe's index and `[tool.uv.sources]` settings, "because uv doesn't inherit them from a dependency". Task 1.1 copies only the extra and the conflicts rule. Yet plan.md › Risks names "PyTorch CUDA 13.2 wheels", which may come from a PyTorch index declared in scanscribe v0.3.0's pyproject. If they do, uv will silently resolve a different torch build here (unverifiable without v0.3.0).
- Fix: add a decision-log entry and an AGENTS.md update. Make task 1.1 state whether v0.3.0 declares a torch index or source, and copy it if so.

**M3. The engine-factory seam is not designed, and the plan departs from ADR-0001 without saying so.**
- Where: plan.md › D1 and › Links ("ADR-0001 … Docling reuses it"), phase 01 task 2.1 ("pick the factory in `service.py`"), and R3 ("the engine factory was called once").
- Evidence from the ADR: ADR-0001 › Decision says "The engine comes from an injected factory with `scanscribe.load_engine`'s signature, loaded at the first job and again only when the language changes."
- Evidence from the code:
  - `EngineFactory` is a Protocol of exactly that signature (src/scanscribe_mcp/ocr_service.py:55-60).
  - `ScanscribeMCPService.__init__` takes one `engine_factory` and falls back to `scanscribe.load_engine` (src/scanscribe_mcp/service.py:70-72).
  - `_TrackedEngine` wraps `recognize` to drop a failed engine (ocr_service.py:105-117, 629-632).
  - `_engine_for` caches the engine by language (ocr_service.py:692-708).
- Gaps:
  - The plan does not say how a document-engine factory is injected. Tests need this for R3 and R6. Options include a second constructor argument or one factory per engine.
  - It does not say whether a Docling engine that raises is dropped and reloaded, as Paddle's is.
  - It does not say what keys the cache, since Docling refuses `lang`.
  - No ADR amendment or new ADR is proposed, and Open questions says "None".
- Where the start-up check belongs: task 2.1 verifies with "config tests", which suggests the "extra installed" check sits in config. If that check also covers the default `paddle` engine, every test that builds `AppConfig()` fails in CI, because CI has no extras (for example tests/stdio_launcher.py:26, tests/http_launcher.py:29). That breaks R1.
- Fix: run the check only when no factory is injected, and detect the extra without importing it (for example `importlib.util.find_spec`), because R10 bans `torch` in `sys.modules`.

**M4. The server instructions and tool descriptions stay Paddle-only, so they tell agents on a Docling server to do things it refuses.**
- Where: plan.md › Impact (lists "start and result tools" and README; server.py is missing) and phase 01 task 3.2 (README only).
- Evidence:
  - src/scanscribe_mcp/server.py:26-61 hard-codes "page-marked text where each page starts with a `--- Page N ---` line". It also advertises "Optional: lang, dpi …, columns (pages with 2+ text columns)" and says cancel "stops a job before its next page".
  - The `start_ocr_job` docstring and field descriptions (features/start_ocr_job/tool.py:32-51) and the `get_ocr_result` docstring (features/get_ocr_result/tool.py:22-29) say the same.
- Why it matters: R5 makes a Docling server refuse `lang` and `columns` > 1, D4 changes cancel to per batch, and D2 changes the output away from page-marked text. Agents read these strings, not the README; over HTTP they arrive through `get_instructions`.
- Fix: add a task that makes the instructions and descriptions follow the engine, with a test.

**M5. Some v0.3.0 facts the design depends on are not backed by the notes.**
- Where: notes.md › Sources, plan.md › R10, and plan.md › D3.
- Rule: AGENTS.md says "Verify library and API behavior against current docs or installed source before relying on it."
- Three facts need evidence:
  - (a) R10 has the tests call the real `extract_source` and `export_document` with a fake engine, while CI syncs no extras (ci.yml:50,63,75). The plan never states that these functions, and Markdown, HTML and JSON export, import and work without `docling_core`. If they need it, R4's first scenario can't run in CI, or it breaks R10.
  - (b) Compose defaults `SCANSCRIBE_MCP_DEVICE` to `gpu:0` (docker-compose.yml:78), which is Paddle's device syntax. D3's override does not say whether `load_document_engine` accepts that value or needs something else (`cuda:0`), and `device`'s description is Paddle-specific (config.py:41-43).
  - (c) Whether `load_document_engine` takes `on_device`, which the existing device reporting relies on (ocr_service.py:699-705).
- Fix: cite the v0.3.0 source or docs for each in notes.md, or add them as checks in task 1.1.

## Nits

- phase 02 task 1.1 Verify: "`test_docker_files.py` passes" cannot hold unchanged. tests/test_docker_files.py:133 asserts `"--extra gpu" in DOCKERFILE`, which an `--extra ${EXTRA}` line breaks. Say the test is updated.
- plan.md › R5 and D1: on a Docling server, `SCANSCRIBE_MCP_DEFAULT_COLUMNS` > 1 would make every job that names no `columns` be refused (ocr_service.py:276). Refuse that setting at start instead.
- plan.md › R5: `options()` always fills `lang` from the config (ocr_service.py:274). The queue log, the `start_ocr_job` reply ("lang en … columns 1", tool.py:64-66) and the result `meta.json` (ocr_service.py:550-552) would then report options that Docling ignores. Say what a Docling job shows instead.
- notes.md › d2 / plan.md › R4: the existing range reply cuts at the inline limit and returns `next_first_page` (ocr_service.py:452-470). The plan does not say how that cut is done for markdown, json and html. JSON can't be built by joining page blocks, so it needs a repeated export of the chosen pages.
- plan.md › D2: `MIME_TYPES` (src/scanscribe_mcp/documents.py:30-41) has no md, json or html entry, so those results download as `application/octet-stream`. Add the entries, or state that this is intended. Keep HTML as an attachment, never served inline, per ADR-0002.
- plan.md › Impact: docs/ARCHITECTURE.md maps attacks to defences (ADR-0002 › Consequences), and the new HTML and JSON outputs and `format` input belong in it; it is not listed.
- plan.md › D3 / ADR-0003: ADR-0003 › Decision fixes the image to "installing the `gpu` extra" with PaddleX's models on `/cache`. D3 extends that decision, but no new or amended ADR is planned (`adr_review: null`), so note it for plan close.
- tests/test_paddle_guard.py:50 checks `scanscribe.paddle_engine`. Task 3.1 should add the equivalent check for scanscribe's Docling module. Its name is unknown without v0.3.0.

## Checked and found consistent

- The named code exists as described: `start_ocr_job`, `get_ocr_job`, `get_ocr_result`, `tests/fakes.py`, `tests/paddle_guard.py`, `tests/test_docs.py`, `tests/test_docker_files.py`, the `models` volume at `/cache`, the Dockerfile's apt libraries, and the 600 s `page_timeout_s` default (config.py:51-53).
- The watchdog and cancel are driven only by `on_page` calls (ocr_service.py:622-625, 723-756). That supports D4's claim that the existing code works per batch, provided v0.3.0 calls `on_page` as notes › d4 describes.
- Task order builds. R1 to R7 and R10 are covered by phase 01; R8 and R9 by phase 02 (manual check).

## Files

- /home/geo/develop/projects/scanscribe-mcp/docs/plans/2026-12-09-docling-engine/plan.md
- /home/geo/develop/projects/scanscribe-mcp/docs/plans/2026-12-09-docling-engine/phases/01-server.md
- /home/geo/develop/projects/scanscribe-mcp/docs/plans/2026-12-09-docling-engine/phases/02-docker.md
- /home/geo/develop/projects/scanscribe-mcp/docs/plans/2026-12-09-docling-engine/notes.md
- /home/geo/develop/projects/scanscribe-mcp/.github/workflows/ci.yml
- /home/geo/develop/projects/scanscribe-mcp/src/scanscribe_mcp/ocr_service.py
- /home/geo/develop/projects/scanscribe-mcp/src/scanscribe_mcp/service.py
- /home/geo/develop/projects/scanscribe-mcp/src/scanscribe_mcp/server.py
- /home/geo/develop/projects/scanscribe-mcp/src/scanscribe_mcp/config.py
- /home/geo/develop/projects/scanscribe-mcp/src/scanscribe_mcp/documents.py
- /home/geo/develop/projects/scanscribe-mcp/src/scanscribe_mcp/features/start_ocr_job/tool.py
- /home/geo/develop/projects/scanscribe-mcp/src/scanscribe_mcp/features/get_ocr_result/tool.py
- /home/geo/develop/projects/scanscribe-mcp/tests/test_docker_files.py
- /home/geo/develop/projects/scanscribe-mcp/tests/test_paddle_guard.py
- /home/geo/develop/projects/scanscribe-mcp/docker-compose.yml
- /home/geo/develop/projects/scanscribe-mcp/docs/adrs/0001-one-worker-injected-engine.md
- /home/geo/develop/projects/scanscribe-mcp/docs/adrs/0003-docker-slim-gpu-wheels.md
- /home/geo/develop/projects/scanscribe-mcp/AGENTS.md
