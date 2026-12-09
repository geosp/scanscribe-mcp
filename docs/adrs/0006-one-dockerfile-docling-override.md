---
status: accepted
date: 2026-12-09
supersedes: null
plan: docs/plans/2026-12-09-docling-engine
---

# ADR-0006: One Dockerfile for both engines, with a Docling compose override

## Context

ADR-0003 builds the image with the `gpu` extra. The Docling engine (ADR-0005) needs the `docling` extra instead: PyTorch with its own CUDA 13 libraries, and about 1.2 GB of model weights downloaded from Hugging Face at the first use. The two images share everything else: the pinned base images, the user, the volumes and the settings. ADR-0003 still holds for the Paddle image. This ADR extends it and does not replace it.

Rejected: a second Dockerfile, because it would duplicate the pinned bases; a compose profile, because both services would start and share a port.

## Decision

We will build both images from one Dockerfile, with `ARG EXTRA=gpu` picking the extra for both `uv sync` steps. `docker-compose.docling.yml` overrides it to `docling`, tags the image `scanscribe-mcp:docling` and sets `SCANSCRIBE_MCP_ENGINE=docling`. It also sets `HF_HOME=/cache/huggingface`, on the `models` volume, and passes `HF_HUB_OFFLINE` through when it is set.

## Consequences

- The plain `docker compose up` still builds and runs Paddle; Docling is `docker compose -f docker-compose.yml -f docker-compose.docling.yml up -d --build`.
- The Docling image is about 6.5 GB. Its host needs NVIDIA driver 580 or later for CUDA 13; Paddle's needs only CUDA 12.6.
- The weights are downloaded once, onto the `models` volume beside PaddleX's models. With `HF_HUB_OFFLINE=1` and a recreated container, it never contacts Hugging Face. `docker compose restart` keeps the old settings.
- Both setups run the same `scanscribe` service, so switching recreates the container and forgets running jobs and upload links.
- Tests check the merged `docker compose config` of both setups. Only the GPU check on a real host tests the Docling image itself.
