Design review: docs/plans/2026-12-09-docling-engine at 153f269. HEAD is 715b069, which adds only review reports, so the plan files are the same.

The plan fixes the right problem. Paddle reads two-column pages straight across, and a structure-aware engine fixes that at the cause rather than patching the output. Reusing the single worker, the watchdog and the cancel paths (D4) is the right place for the new logic. Six problems need answers before work starts, mostly about dependencies, CI and the container.

I did not read scanscribe v0.3.0's own source, because the brief kept me inside this repository. So I could not check the `load_document_engine` and `extract_source` signatures, the device syntax, or v0.3.0's PyTorch index settings. Findings that depend on them say so.

## Major

**M1. The `licenses` CI job will fail the phase 01 PR, and the plan doesn't mention it.**
- Where: plan.md › Risks ("The lock grows by PyTorch's wheels → CI syncs without extras, so CI time is unchanged (R10)"); phase 01 task 1.1.
- What's wrong: the `licenses` job (`.github/workflows/ci.yml:176-210`) runs `dependency-review-action` on dependencies the PR adds to the lock, whatever CI installs. Its exemption list names the Paddle and `nvidia-*-cu12` wheels by name. The comment there says "Review this list when the extras change" (ci.yml:200-201).
- Why it matters: a `docling` extra brings torch, transformers, triton and the CUDA 13 `nvidia-*` wheels into `uv.lock`. Their licences are proprietary or mixed, so the job fails and `ci-ok` fails with it (ci.yml:219).
- Fix: add a task to update `allow-dependencies-licenses`, and a decision-log entry, since the existing exemptions are an owner decision (ci.yml:194).

**M2. Task 1.1 leaves out the PyTorch index and source settings.**
- Where: plan.md › What changes; phase 01 task 1.1 ("add the `docling` extra and the three-extra `conflicts` rule").
- What's wrong: `pyproject.toml:29-30` says the extras, conflicts rule, index and source "are copied from scanscribe … uv doesn't inherit them from a dependency". AGENTS.md says the same for Paddle.
- Why it matters: the plan's own Risks section expects "PyTorch CUDA 13.2 wheels", which normally come from a PyTorch index, not PyPI. Copying only the extra and the conflicts rule would let uv resolve PyPI's torch build with a different CUDA, which the manual check might only catch in phase 02.
- Fix: say whether v0.3.0 needs a `[[tool.uv.index]]` and a `[tool.uv.sources]` entry for torch, and copy them in task 1.1. I couldn't check this inside the repo.

**M3. The plan changes hard constraints in AGENTS.md without saying so or logging it.**
- Where: plan.md › Non-goals ("Docling on CPU or outside Linux: scanscribe doesn't support it"); Impact doesn't list AGENTS.md or docs/decision-log.md.
- What's wrong: AGENTS.md's hard constraints say "Install exactly one OCR engine build, through `gpu` and `cpu` extras" and "Use the GPU when available and the CPU otherwise". A `docling` extra and a GPU-only engine break both.
- Why it matters: the working rules say "Record changes to constraints … in docs/decision-log.md" and "Ask before any materially irreversible choice". `grep -i docling` finds nothing in decision-log.md or AGENTS.md. ADR-0003 ("installing the `gpu` extra", "PaddleX's models on the `models` volume") and ADR-0001 ("a factory with `scanscribe.load_engine`'s signature … again only when the language changes") are also extended without a note on whether to amend or supersede them.
- Fix: add tasks for the decision-log entry, the AGENTS.md wording and the ADR follow-up.

**M4. D1's start-up check is ambiguous: applied to Paddle it breaks R1 and the tests; applied only to Docling, the plan should say so.**
- Where: plan.md › Decisions › D1 ("the server refuses to start if the chosen engine's extra isn't installed"); phase 01 task 2.1 ("refuse to start when the extra is missing").
- What's wrong: today a Paddle server starts without any extra. CI runs `uv sync --locked` with no extras (ci.yml:50,63,75). The subprocess tests start the real server with an injected fake (`tests/stdio_launcher.py:27`, `ScanscribeMCPService(config, FakeEngineFactory(...))`; `service.py:72` falls back to `scanscribe.load_engine` only when none is injected).
- Why it matters: if the check covers the default `paddle` engine, or runs when a factory is injected, every server-start test fails and R1 ("errors unchanged") is broken. The check also must not import torch, transformers or docling_core, or R10's guard fires.
- Fix: say "Docling only, skipped when a factory is injected, checked by `find_spec` without importing".

**M5. The base compose file's device default may not suit Docling, and the override doesn't set it.**
- Where: plan.md › Decisions › D3 (the override sets `EXTRA`, the tag, `SCANSCRIBE_MCP_ENGINE` and `HF_HOME`, but not the device); phase 02 task 1.2.
- What's wrong: `docker-compose.yml` defaults `SCANSCRIBE_MCP_DEVICE: ${SCANSCRIBE_MCP_DEVICE:-gpu:0}`, and `tests/test_docker_files.py:69` relies on that default. `gpu:0` is PaddlePaddle's syntax; PyTorch uses `cuda:0`.
- Why it matters: if `load_document_engine` doesn't accept `gpu:0`, every Docling job in the container fails, and only the phase 02 manual check would catch it. I couldn't check this.
- Fix: state the device string Docling takes and set it in `docker-compose.docling.yml` if it differs. Add an assertion to the merged-config test in task 1.2.

**M6. Simplicity: `json` and `html` serve no stated need, and they cause the hardest part of D2.**
- Where: plan.md › Why ("Study tools get far better input from its Markdown"); R4 ("`text` (default), `markdown`, `json` or `html`"); notes.md#d2.
- What's wrong: the only consumer named is `study-book-chapter`, and the only gain claimed is Markdown. `json` and `html` are built for a need nobody stated.
- Why it matters: `OcrService.result` (`ocr_service.py:451-467`) cuts a page range at `MAX_INLINE_CHARS` by joining per-page blocks and returns `next_first_page`. Page blocks join cleanly for text and Markdown, but not into valid JSON or HTML. Those need the largest page prefix that fits, found by re-exporting, and notes.md#d2 only covers page numbering, not this cut. They also need new `MIME_TYPES` entries (`documents.py:30-41` knows only `txt` among text formats, so `.md`, `.json` and `.html` downloads come back as `application/octet-stream`).
- Fix: offer `text` and `markdown` now, or describe the cut-to-fit rule for `json` and `html` in notes.md#d2.

## Nits

- **Phase 01 task 3.1, R10:** `tests/paddle_guard.py` tags its message "R24" and `test_paddle_guard.py` checks only paddle and paddleocr. Widening `ENGINE_MODULES` means editing existing tests, which goes against R1's "without edits to existing tests". Narrow R1's wording.
- **Phase 02 task 1.1:** `tests/test_docker_files.py:134` asserts `"--extra gpu" in DOCKERFILE`, which `--extra ${EXTRA}` breaks. Name the test change instead of "test_docker_files.py passes".
- **R5, `config.py:39,121-122`:** `SCANSCRIBE_MCP_DEFAULT_COLUMNS>1` on a Docling server passes start-up, then every job without `columns` is either refused or silently breaks R5. Check it at start-up with D1's check.
- **R5 and the compose file's `SCANSCRIBE_MCP_LANGS: en`:** Docling jobs still get `lang=en` filled in (`ocr_service.py:261`). It then shows in `job_fields` (`results.py:40-47`), the logs and the stored result's metadata (`ocr_service.py:558`), and keys the engine cache (`ocr_service.py:678`), all for a language Docling ignores. Say whether Docling jobs report no lang.
- **D4, `ocr_service.py:724-726`:** the watchdog message "page N (recognizing it, or rendering the next page)" is wrong for a batch. D4 changes only the README, so the error users see stays misleading.
- **Phase 01 task 2.3, `ocr_service.py:103-116,586-590`:** the Paddle path wraps the engine in `_TrackedEngine` and drops it after an engine error. The plan doesn't say whether a Docling engine error (for example CUDA running out of memory) also drops and reloads the engine.
- **D2, `jobs.py:5,85`:** `Job.pages` is `list[list[str]]` and jobs.py says "Nothing here imports MCP or scanscribe". Keeping a `DocumentResult` on the job breaks that, and its size held for `job_retention_s` (24 h) is unknown. Say where it lives.
- **Impact:** `server.py:38-57` (the server instructions) and the docstring of the `get_ocr_result` tool ("Each page starts with a `--- Page N ---` line") are missing. Both become wrong for `markdown`, `json` and `html`.
- **Rollout & rollback:** switching between the Paddle and Docling compose files recreates the same `scanscribe` service. That drops in-memory jobs and upload links (ADR-0002 consequences). It also leaves about 1.2 GB under `/cache/huggingface` on rollback (removal is covered only in phase 02 task 2.1). Add a one-line note: drain jobs before switching.

Relevant files:
- /home/geo/develop/projects/scanscribe-mcp/docs/plans/2026-12-09-docling-engine/plan.md
- /home/geo/develop/projects/scanscribe-mcp/docs/plans/2026-12-09-docling-engine/phases/01-server.md
- /home/geo/develop/projects/scanscribe-mcp/docs/plans/2026-12-09-docling-engine/phases/02-docker.md
- /home/geo/develop/projects/scanscribe-mcp/docs/plans/2026-12-09-docling-engine/notes.md
- /home/geo/develop/projects/scanscribe-mcp/.github/workflows/ci.yml
- /home/geo/develop/projects/scanscribe-mcp/pyproject.toml
- /home/geo/develop/projects/scanscribe-mcp/docker-compose.yml
- /home/geo/develop/projects/scanscribe-mcp/src/scanscribe_mcp/ocr_service.py
- /home/geo/develop/projects/scanscribe-mcp/src/scanscribe_mcp/config.py
- /home/geo/develop/projects/scanscribe-mcp/src/scanscribe_mcp/documents.py
- /home/geo/develop/projects/scanscribe-mcp/src/scanscribe_mcp/jobs.py
- /home/geo/develop/projects/scanscribe-mcp/tests/test_docker_files.py
- /home/geo/develop/projects/scanscribe-mcp/tests/paddle_guard.py
- /home/geo/develop/projects/scanscribe-mcp/tests/stdio_launcher.py
- /home/geo/develop/projects/scanscribe-mcp/AGENTS.md
