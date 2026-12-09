# Manual check · Docling JSON results on the GPU · 2026-12-09

Phase 01, task 4.1 of [the JSON plan](../../plans/2026-12-09-json-output/phases/01-json.md). The check rebuilds the Docling image and runs one `format=json` job through the HTTP server. It then validates the whole result, its download and a page range against the schema read from the server's MCP resource (R3–R11).

> [!NOTE]
> Run by an agent (Claude Code in VS Code) on the owner's machine; the owner delegated the run. The stack ran as the repository's own compose project with the owner's `.env`. The token was loaded into the shell and never printed.

- **Result:** pass. The job ran on `gpu:0`. The schema resource was listed as `application/schema+json` and is a valid JSON Schema 2020-12. The whole result, its download and the page range 2–3 each validated against it. The download was byte-identical to the inline result. The page numbers came back as `page_footer` blocks.
- **Machine:** AMD Ryzen 9 8945HS, NVIDIA GeForce RTX 3060 12 GB (driver 610.43.03, CUDA 13.3), NVIDIA Container Toolkit 1.19.1, Docker 29.6.2 with Compose 5.3.1, Fedora Linux 44 (kernel 7.1.7)
- **Versions:**
  - image built from commit 608c5af: image `sha256:48f675324e8c…` (6.53 GB);
  - rerun after the implementation review's fixes, on an image rebuilt from commit 5cd51ab: image `sha256:0f7ec56ad24d…` (6.53 GB);
  - in the image: scanscribe 0.3.0, mcp-service-kit 0.3.0, fastmcp 4.2.4, torch 2.15.0, transformers 5.27.0, docling-core 2.110.0;
  - on the host: jsonschema 4.26.0;
  - model `ibm-granite/granite-docling-v2-500m` at scanscribe's pinned revision, from the cache on the `models` volume.
- **Who ran it:** an agent, delegated by the owner (see the note above)
- **Input:** four 1700 x 2200 PNG pages drawn by [make_pages.py](../2026-12-09-docling-gpu-check/make_pages.py) in Liberation Serif. Each has a heading, two columns of four paragraphs and a page number, all text written for the earlier check. No book material was used.

## Commands

[check_json.py](check_json.py) drives the server over MCP. It reads the schema from the resource, uploads the pages through an upload link, runs one `format=json` job, then validates:

- the whole result returned inline;
- the stored download;
- `get_ocr_result` with `first_page=2, last_page=3`.

It exits non-zero on any failed check.

```bash
cd /path/to/scanscribe-mcp
DOCLING="-f docker-compose.yml -f docker-compose.docling.yml"
W=/tmp/json-check && mkdir -p $W/pages
python3 docs/demos/2026-12-09-docling-gpu-check/make_pages.py $W/pages 4

docker compose $DOCLING build                                   # rebuild only
docker compose $DOCLING up -d                                   # recreated on the new image
(set -a; . ./.env; set +a
 uv run python docs/demos/2026-12-09-docling-json/check_json.py $W/pages 2 3)
```

## Observations

| Step | Observed |
| --- | --- |
| Build | `scanscribe-mcp:docling`, 6.53 GB, from the cached base layers |
| Start | the container was recreated on the new image and was healthy within 30 s |
| Schema resource | `scanscribe://schemas/document-v1.json` listed with `application/schema+json`; `check_schema` passed |
| Job, `format=json`, 4 pages | queued as `(Docling, dpi 200, format json)`; succeeded in 14.3 s (engine load included) on `gpu:0`; `truncated_pages: []`, `unreadable_pages: []` |
| Whole result | `Job …: 4 pages, 16751 characters.`, inline and not cut (`next_first_page` null); `schema` field named the resource; valid; `schema_version` 1, engine `docling`; pages 1–4; 40 blocks: 4 `heading`, 32 `paragraph`, 4 `page_footer`, all with a `bbox` |
| Download | `ocr-<job id>.json`, `application/json`, sent as an attachment; byte-identical to the inline result; valid |
| Page range 2–3 | `Pages 2 to 3 of 4.`; one document of pages 2 and 3, 8,439 characters; `schema` field present; valid |
| Rerun at 5cd51ab | after the implementation review changed the range check and the `output_path` reply: rebuilt in 3 s from cached layers; the job succeeded in 13.7 s on `gpu:0`; every check passed again with the same results (16,751 and 8,439 characters, the same kinds and boxes) |
| Page 1's blocks | heading at order 0 with `level` 1, then column 1's four paragraphs, then column 2's, each with its box, then the page number `1` as `page_footer` at order 9 |

For comparison, the earlier check's Markdown result for the same four pages had 8,255 characters, so JSON is about twice as long here.

Not checked here:
- a JSON reply cut at `SCANSCRIBE_MCP_MAX_INLINE_CHARS`: these four pages fit in the default 50,000 characters;
- tables, footnotes and the other block kinds: these pages have none.

The tests cover both, with fake engines and scanscribe's own writer.
