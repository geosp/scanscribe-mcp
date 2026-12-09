# Reviews · Upgrade scanscribe to v0.3.0 and offer the Docling engine

## 2026-12-09 · design-review · plan · round 1 · changes-requested
Commit: 153f269e85f1cca0215c78a91246b10bb9a16974 (plan files; reports saved up to 2c3c1708bd79e3952023a2f8172b25849295bff4)
Reviewers: fresh reader ✅ · codebase fit ✅ · zoom out ✅
Raw reports: docs/reviews/2026-12-09-docling-engine/raw/design-review-01-*.md (the fresh reader's was re-typed: save-report refused it)

| ID | Sev | Lens | Finding | Resolution |
| --- | --- | --- | --- | --- |
| F1 | Major | codebase fit, zoom out | `licenses` CI job fails on torch/CUDA 13 wheels in uv.lock; plan says CI unchanged | open |
| F2 | Major | codebase fit, zoom out | AGENTS.md hard constraints (two extras, GPU-else-CPU) change with no decision-log entry, AGENTS.md edit or ADR follow-up | open |
| F3 | Major | codebase fit, zoom out | Task 1.1 may miss a PyTorch index/source to copy from v0.3.0 | open |
| F4 | Major | codebase fit, zoom out | Document-engine factory injection, drop-on-error, cache key and D1 start check (Paddle? injected? import-free?) undesigned; ADR-0001 extended silently | open |
| F5 | Major | codebase fit | Server instructions and tool descriptions stay Paddle-only (`--- Page N ---`, lang, columns, per-page cancel) | open |
| F6 | Major | codebase fit | v0.3.0 facts unverified: export/extract without docling_core, device syntax, `on_device` | open |
| F7 | Major | zoom out | Compose `gpu:0` default may not suit Docling | open |
| F8 | Major | zoom out, codebase fit | json/html serve no stated need; range cut-to-fit undefined for them; no MIME types | open |
| F9 | Major | fresh reader | Summary omits flagged pages and Paddle text-only; main risk differs from Risks; two-column claim vs R5 unexplained | open |
| F10 | Major | fresh reader | Undefined: manual check, watchdog/on_page, scanscribe API names | open |
| F11 | Major | fresh reader | D4 doesn't explain how per-page watchdog/cancel become per batch | open |
| F12 | Major | fresh reader | R6 has no mechanism (source, field name, Paddle value) | open |
| F13 | Major | fresh reader | R8 vs D3: offline mode and HF cache on the models volume not stated | open |
| F14 | Major | fresh reader | No mechanism for a Docling server without a GPU | open |
| F15 | Major | fresh reader | D1's start refusal has no requirement or test | open |
| N1 | Nit | codebase fit, zoom out | test_docker_files.py asserts `--extra gpu`; must change, not just pass | open |
| N2 | Nit | codebase fit, zoom out | DEFAULT_COLUMNS>1 on Docling should be refused at start | open |
| N3 | Nit | codebase fit, zoom out | Docling jobs still report/log/store lang and columns | open |
| N4 | Nit | codebase fit | MIME_TYPES lacks md/json/html; HTML must stay an attachment (ADR-0002) | open |
| N5 | Nit | codebase fit | docs/ARCHITECTURE.md not in Impact | open |
| N6 | Nit | codebase fit, zoom out | Guard test needs Docling module check; contradicts R1 "no edits to existing tests" | open |
| N7 | Nit | zoom out | Watchdog message says "page N", wrong for a batch | open |
| N8 | Nit | zoom out | Where a DocumentResult lives on the job (jobs.py imports no scanscribe) | open |
| N9 | Nit | zoom out | Rollout: switching compose files drops in-memory jobs; weights left on rollback | open |
| N10 | Nit | fresh reader | R3, R4, R5, R7, R8, R10 hold more than one rule | open |
| N11 | Nit | fresh reader | Minor undefined terms (page-marked text, models volume, token cap, conflicts rule, ...) | open |
| N12 | Nit | codebase fit | ADR-0003 extended by D3; note for close | open |
