---
phase: 2
title: Docling image and GPU check
status: draft
branch: null
base: null
delivers: [R8, R9]
design_review: { status: changes-requested, rounds: 1, last: 2026-12-09 }
impl_review: { status: none, rounds: 0, last: null }
approved: null
---

# Phase 02 · Docling image and GPU check

## Goal

`docker compose -f docker-compose.yml -f docker-compose.docling.yml up -d --build` runs a Docling
server on the GPU, offline once its weights are on the `models` volume.

## Tasks

### 1. Image

- [ ] 1.1 Add `ARG EXTRA=gpu` to the Dockerfile and create `/cache/huggingface` (D3). Verify: the default build still installs `gpu`; `test_docker_files.py` passes.
- [ ] 1.2 Add `docker-compose.docling.yml` with `EXTRA=docling`, image tag, `SCANSCRIBE_MCP_ENGINE=docling`, `HF_HOME` and an optional `HF_HUB_OFFLINE` (D3, R8). Verify: a `test_docker_files.py` test on the merged `docker compose config`.

### 2. Docs and manual check

- [ ] 2.1 README: run the Docling image, pre-fetch the weights, remove them with `hf cache rm`, driver needs (R8). Verify: docs tests pass.
- [ ] 2.2 Manual GPU check on self-made pages: build, first job online, second with `HF_HUB_OFFLINE=1`, a Markdown result, a cancel (R8, R9). Verify: device, driver and outcomes logged in `reviews.md`, no book text.
