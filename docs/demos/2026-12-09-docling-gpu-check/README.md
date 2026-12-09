# Manual check · Docling on the GPU · 2026-12-09

Phase 02, task 2.2 of [the Docling plan](../../plans/2026-12-09-docling-engine/phases/02-docker.md): build the Docling image, fetch the weights, run a Markdown job, restart with `HF_HUB_OFFLINE=1` and run a text job, and cancel a job during its first batch (R14, R15, R16).

> [!NOTE]
> Run by an agent (Claude Code in VS Code) on the owner's machine; the owner delegated the run. The stack ran as the repository's own compose project with the owner's `.env`; the token was loaded into the shell and never printed. The weights went to the existing `scanscribe-mcp_models` volume.

- **Result:** pass. Every job ran on `gpu:0`; Markdown and text results came back with headings and both columns in reading order; the offline container read the cached weights; a cancel during the first batch stopped the job after that batch. No page was flagged.
- **Machine:** AMD Ryzen 9 8945HS, NVIDIA GeForce RTX 3060 12 GB (driver 610.43.03, CUDA 13.3), NVIDIA Container Toolkit 1.19.1, Docker 29.6.2 with Compose 5.3.1, Fedora Linux 44 (kernel 7.1.7)
- **Versions:** image built from commit fc41bfc (`Dockerfile`, `docker-compose.docling.yml`, `src/`, `pyproject.toml`, `uv.lock` unchanged since; `README.md`, which the image also copies, has changed since only in its text), image `sha256:db0223704894…` (6.53 GB); scanscribe 0.3.0, mcp-service-kit 0.3.0, fastmcp 4.2.4, torch 2.15.0, torchvision 0.29.2, transformers 5.27.0, docling-core 2.110.0; model `ibm-granite/granite-docling-v2-500m` at scanscribe's pinned revision
- **Who ran it:** an agent, delegated by the owner (see the note above)
- **Input:** nine 1700 x 2200 PNG pages drawn by [make_pages.py](make_pages.py) in Liberation Serif: a heading, two columns of four paragraphs and a page number, all text written for this check. No book material was used.

## Commands

```bash
cd /path/to/scanscribe-mcp
DOCLING="-f docker-compose.yml -f docker-compose.docling.yml"
W=/tmp/docling-gpu-check && mkdir -p $W/pages $W/four
python3 docs/demos/2026-12-09-docling-gpu-check/make_pages.py $W/pages 9
cp $W/pages/p0[1-4].png $W/four/
run() {   # <folder> <format> [cancel]: one job through an upload link, from the host
  (set -a; . ./.env; set +a
   uv run python docs/demos/2026-12-09-docling-gpu-check/check_client.py "$@")
}

docker compose $DOCLING build                                   # 11 min
docker compose $DOCLING run --rm scanscribe \
  python -c "import scanscribe; scanscribe.load_document_engine(None)"   # README pre-fetch
docker compose $DOCLING run --rm scanscribe hf cache ls
docker compose $DOCLING run --rm scanscribe \
  hf cache rm --dry-run -y model/ibm-granite/granite-docling-v2-500m

docker compose $DOCLING up -d
run $W/four markdown                                            # job 1
HF_HUB_OFFLINE=1 docker compose $DOCLING up -d                  # recreated, offline
docker compose $DOCLING exec scanscribe printenv HF_HUB_OFFLINE
run $W/four text                                                # job 2
run $W/pages text cancel                                        # job 3: 9 pages, cancelled
run $W/four markdown                                            # job 4, GPU memory sampled
docker compose $DOCLING down                                    # volumes kept
```

## Observations

| Step | Observed |
| --- | --- |
| Build | `scanscribe-mcp:docling`, 6.53 GB, in 11 min 2 s (Paddle's image is 7.72 GB) |
| Pre-fetch | `Using device: gpu:0`, weights loaded, 46 s including the download; `hf cache ls` showed `model/ibm-granite/granite-docling…` at 1.2G on the `models` volume |
| Removal command | `hf cache rm --dry-run -y` found 1 repo, 1 revision, 1.2G and deleted nothing. Without `-y` it waits for a confirmation a non-interactive `run` can't give, so the README's command now has `-y` |
| Start | healthy in 15 s; log: `OCR worker started; engine docling; languages -; local paths disabled` |
| Job 1, Markdown, 4 pages | succeeded in 13.5 s (engine load included) on `gpu:0`; `## Section 1: Garden notes`, then column 1's four paragraphs, then column 2's, each page after its `<!-- page N -->` line; page numbers kept as their own block; 8,255 characters; stored as `.md`; `truncated_pages: []`, `unreadable_pages: []`; no `lang` or `columns` in the status |
| Offline restart | the recreated container had `HF_HUB_OFFLINE=1` |
| Job 2, text, 4 pages, offline | succeeded in 12.8 s (engine loaded from the cached weights with `HF_HUB_OFFLINE=1`; the network itself was not blocked); `--- Page 1 ---`, `Section 1: Garden notes`, the paragraphs in column order; 8,198 characters; stored as `.txt` |
| Job 3, 9 pages, cancelled | cancel requested 1 s after start, at page 4 of 9 (the first batch being read); the reply said the job stops after the batch; the job ended `cancelled` 6.7 s later at page 4 of 9: pages 5 to 9 were never read |
| Job 4, Markdown, 4 pages, warm | succeeded in 7.6 s (about 0.53 pages/s); GPU memory, sampled every 0.5 s, stayed at 2,737 MiB in use for the whole job |
| Stop | `docker compose down` removed the container and network; `scanscribe-mcp_documents` and `scanscribe-mcp_models` kept |

Not checked here: a page that runs to the token cap (none of these pages is long enough), and the watchdog firing on a real batch; both are covered by the tests with a fake engine.
