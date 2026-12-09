---
phase: 2
title: Docling image and GPU check
status: in-progress
branch: feat/14-docling-engine
base: 3effbed26bd47c0bce233f803dbaec034b482fd6
delivers: [R14, R15, R16]
design_review: { status: passed, rounds: 1, last: 2026-12-09 }
impl_review: { status: changes-requested, rounds: 1, last: 2026-12-09 }
approved: 2026-12-09
---

# Phase 02 · Docling image and GPU check

## Goal

`docker compose -f docker-compose.yml -f docker-compose.docling.yml up -d --build` runs a Docling
server on the GPU, offline once its weights are on the `models` volume.

## Tasks

### 1. Image

- [x] 1.1 Add `ARG EXTRA=gpu` to the Dockerfile and create `/cache/huggingface` (D3). Verify: `test_docker_files.py` checks the default build still installs `gpu` (its `--extra gpu` assertion updated).
- [x] 1.2 Add `docker-compose.docling.yml`: `EXTRA=docling`, the `scanscribe-mcp:docling` tag, `SCANSCRIBE_MCP_ENGINE`, `HF_HOME`, `HF_HUB_OFFLINE` passthrough (D3, R14). Verify: a `test_docker_files.py` test on the merged `docker compose config`.

### 2. Docs and manual check

- [x] 2.1 README: run the Docling image, the minimum driver, pre-fetch the weights, remove them with `hf cache rm`, drain jobs before switching (R15). Verify: docs tests pass.
- [x] 2.2 Manual check on self-made pages: build, a first online Markdown job, a second with `HF_HUB_OFFLINE=1`, a cancel (R15, R16). Verify: `docs/demos/<date>-docling-gpu/README.md` names the GPU, driver and outcomes, with no book text.
