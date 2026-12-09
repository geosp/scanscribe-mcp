# Reviews · Upgrade scanscribe to v0.3.0 and offer the Docling engine

## 2026-12-09 · design-review · plan · round 1 · changes-requested
Commit: 153f269e85f1cca0215c78a91246b10bb9a16974 (plan files; reports saved up to 2c3c1708bd79e3952023a2f8172b25849295bff4)
Reviewers: fresh reader ✅ · codebase fit ✅ · zoom out ✅
Raw reports: docs/reviews/2026-12-09-docling-engine/raw/design-review-01-*.md (the fresh reader's was re-typed: save-report refused it)

| ID | Sev | Lens | Finding | Resolution |
| --- | --- | --- | --- | --- |
| F1 | Major | codebase fit, zoom out | `licenses` CI job fails on torch/CUDA 13 wheels in uv.lock; plan says CI unchanged | fixed: task 1.2, Risks |
| F2 | Major | codebase fit, zoom out | AGENTS.md hard constraints (two extras, GPU-else-CPU) change with no decision-log entry, AGENTS.md edit or ADR follow-up | fixed: task 1.3, Links |
| F3 | Major | codebase fit, zoom out | Task 1.1 may miss a PyTorch index/source to copy from v0.3.0 | contested: integration.md says PyTorch comes from PyPI, no index (notes.md#sources) |
| F4 | Major | codebase fit, zoom out | Document-engine factory injection, drop-on-error, cache key and D1 start check (Paddle? injected? import-free?) undesigned; ADR-0001 extended silently | fixed: D1, D5, R4, R12 |
| F5 | Major | codebase fit | Server instructions and tool descriptions stay Paddle-only (`--- Page N ---`, lang, columns, per-page cancel) | fixed: task 3.1 |
| F6 | Major | codebase fit | v0.3.0 facts unverified: export/extract without docling_core, device syntax, `on_device` | fixed: notes.md#sources |
| F7 | Major | zoom out | Compose `gpu:0` default may not suit Docling | contested: resolve_device accepts gpu:N (notes.md#sources) |
| F8 | Major | zoom out, codebase fit | json/html serve no stated need; range cut-to-fit undefined for them; no MIME types | fixed: json/html dropped by the owner (Non-goals); D2, notes.md#d2 |
| F9 | Major | fresh reader | Summary omits flagged pages and Paddle text-only; main risk differs from Risks; two-column claim vs R5 unexplained | fixed: Summary |
| F10 | Major | fresh reader | Undefined: manual check, watchdog/on_page, scanscribe API names | fixed: Terms |
| F11 | Major | fresh reader | D4 doesn't explain how per-page watchdog/cancel become per batch | fixed: D4 |
| F12 | Major | fresh reader | R6 has no mechanism (source, field name, Paddle value) | fixed: D6, R9 |
| F13 | Major | fresh reader | R8 vs D3: offline mode and HF cache on the models volume not stated | fixed: D3, R14, R15 |
| F14 | Major | fresh reader | No mechanism for a Docling server without a GPU | fixed: R13 |
| F15 | Major | fresh reader | D1's start refusal has no requirement or test | fixed: R12 |
| N1 | Nit | codebase fit, zoom out | test_docker_files.py asserts `--extra gpu`; must change, not just pass | fixed: phase 02 task 1.1 |
| N2 | Nit | codebase fit, zoom out | DEFAULT_COLUMNS>1 on Docling should be refused at start | fixed: D1 |
| N3 | Nit | codebase fit, zoom out | Docling jobs still report/log/store lang and columns | fixed: D5, task 2.2 |
| N4 | Nit | codebase fit | MIME_TYPES lacks md/json/html; HTML must stay an attachment (ADR-0002) | fixed: task 2.3, 3.3 |
| N5 | Nit | codebase fit | docs/ARCHITECTURE.md not in Impact | fixed: Impact, task 3.3 |
| N6 | Nit | codebase fit, zoom out | Guard test needs Docling module check; contradicts R1 "no edits to existing tests" | fixed: R1 wording, task 3.2 |
| N7 | Nit | zoom out | Watchdog message says "page N", wrong for a batch | fixed: R10, D4 |
| N8 | Nit | zoom out | Where a DocumentResult lives on the job (jobs.py imports no scanscribe) | fixed: D2 |
| N9 | Nit | zoom out | Rollout: switching compose files drops in-memory jobs; weights left on rollback | fixed: Rollout |
| N10 | Nit | fresh reader | R3, R4, R5, R7, R8, R10 hold more than one rule | fixed: R3-R17 split |
| N11 | Nit | fresh reader | Minor undefined terms (page-marked text, models volume, token cap, conflicts rule, ...) | fixed: Terms |
| N12 | Nit | codebase fit | ADR-0003 extended by D3; note for close | fixed: Links |

## 2026-12-09 · approved · plan (phases 01, 02)

## 2026-12-09 · impl-review · phase 01 · round 1 · passed
Diff: 190c809da28c6e115a1bad03dfcfd559f2caeeab..53c2e380c3ee85e7769ceed2e1ca07ac1890cd55 (frozen)
Reviewers: contract ✅ (small profile: contract lens only)
Raw report: docs/reviews/2026-12-09-docling-engine/raw/impl-review-01-contract.md

| ID | Sev | Lens | Finding | Resolution |
| --- | --- | --- | --- | --- |
| I1 | Nit | contract | R2: no test checks the three-extra conflicts rule | fixed: test_the_three_extras_conflict (tests/test_docling.py) |
| I2 | Nit | contract | D1/R12: start-up check omits torchvision | fixed: torchvision in DOCLING_MODULES (service.py); test_a_missing_torchvision_stops_the_server |
| I3 | Nit | contract | D2: Paddle results rebuilt from lines, two result paths | contested: keeping Paddle's lines leaves Paddle results untouched (R1); both paths tested |
| I4 | Nit | contract | D2: document_block copies scanscribe's private writer rules | accepted: the export-equality test catches drift on a scanscribe bump |
| I5 | Nit | contract | 2.3: _TrackedDocumentEngine repeats _TrackedEngine's pattern | accepted: 8 lines; the two engines have different protocols |
| I6 | Nit | contract | 2.2: dpi range check duplicated in both option branches | fixed: one _check_dpi (ocr_service.py), Paddle's check order kept; test_dpi_limits_hold_on_both_engines |
| I7 | Nit | contract | D5: _engine_for picks Docling on lang is None, not options.engine | fixed: _engine_for chooses by options.engine (ocr_service.py); pinned by tests/test_docling.py |
| I8 | Nit | contract | D5: load_document_engine default set in service and OcrService | accepted: the service is OcrService's only production caller |
| I9 | Nit | contract | R10: watchdog during page render names a one-page batch | accepted: the message is still roughly right while the next page renders |
| I10 | Nit | contract | R1: Paddle agent-facing text re-wrapped and extended | contested: R1 covers tools, results and errors; task 3.1 asked for engine-aware text |
| I11 | Nit | contract | 2.3: succeeded_pages is dead code | fixed: succeeded_pages removed (ocr_service.py) |

## 2026-12-09 · done · phase 01
Verification: every AGENTS.md check from a clean clone of 999336b (302 tests passed); CI green on PR #15 at 999336b. No manual check in this phase: the real engine on a GPU is phase 02 (R16).

## 2026-12-09 · impl-review · phase 02 · round 1 · changes-requested
Diff: 3effbed26bd47c0bce233f803dbaec034b482fd6..cfbca8418bc24132312d1df53340adb105602f75 (frozen)
Reviewers: contract ✅ (small profile: contract lens only)
Raw report: docs/reviews/2026-12-09-docling-engine/raw/impl-review-02-contract.md

| ID | Sev | Lens | Finding | Resolution |
| --- | --- | --- | --- | --- |
| J1 | Major | contract | R15/2.1: README says set `HF_HUB_OFFLINE=1` in `.env` "and restart"; `docker compose restart` keeps the old environment, so the container stays online | fixed: test_offline_mode_from_the_env_file_reaches_the_container (tests/test_docker_files.py); README says `up -d` |
| J2 | Nit | contract | D3/1.1: `/cache/huggingface` test also matches the Dockerfile comment; deleting the `mkdir` passes | fixed: test_the_default_build_installs_the_gpu_extra matches the `mkdir -p` line |
| J3 | Nit | contract | 2.1: README settings list, `models` volume row, "fixed in the image" line and docker-compose.yml volume comment still Paddle-only | fixed: README settings list, volume row and cache line; docker-compose.yml comment |
| J4 | Nit | contract | 2.1: README gives CUDA 13.2, not a minimum driver number (Risks says "README states the minimum") | fixed: README gives driver 580+ (CUDA 13.x minor version compatibility; R595 is 13.2's branch), per NVIDIA's CUDA release notes |
| J5 | Nit | contract | 2.1: weight removal run only with `--dry-run` | accepted: a real delete costs a 1.2 GB re-download; the dry run found the repo |
| J6 | Nit | contract | R15/2.2: no job downloaded the weights itself; the pre-fetch did | accepted: the pre-fetch and a job load through the same HF_HOME as the same user |
| J7 | Nit | contract | R15: demo says "no network allowed"; only `HF_HUB_OFFLINE=1` was set | fixed: demo record says only HF_HUB_OFFLINE=1 was set |
| J8 | Nit | contract | 2.2: demo says image inputs unchanged since fc41bfc; README.md (copied into the image) changed in 2957bc9 | fixed: demo record notes README.md changed only in its text |
| J9 | Nit | contract | 2.2: demo folder `-docling-gpu-check` vs task's `-docling-gpu` | accepted: a more specific slug; the task's name is a pattern |
| J10 | Nit | contract | plan.md phase table shows 02 at 0/4 tasks | fixed: plan.md phase table 4/4 |
| J11 | Nit | contract | 2.2: demo check_client.py repeats the earlier demo's flow; upload doesn't raise on failure | fixed: raise_for_status() after the upload; repetition accepted, demos stand alone |

## 2026-12-09 · done · phase 02
Verification: every AGENTS.md check from a clean clone of cbca93a (305 tests passed). Manual check: docs/demos/2026-12-09-docling-gpu-check/README.md (R14, R15, R16 on an RTX 3060). No second impl-review round: the owner went to done after round 1's fixes; J1 is pinned by test_offline_mode_from_the_env_file_reaches_the_container. CI on PR #15 runs once these commits are pushed.

## 2026-12-09 · ADR review
In force, reviewed: ADR-0001, ADR-0002, ADR-0003, ADR-0004.
Created: ADR-0005 (D1, D4, D5; extends ADR-0001), ADR-0006 (D3; extends ADR-0003). D2 and D6 judged tool-contract details, not ADRs (owner's choice).
