# scanscribe-mcp

MCP server that OCRs scanned PDFs and page-image folders into page-marked text or Markdown with [scanscribe](https://github.com/geosp/scanscribe), on the GPU when available.

An agent starts an OCR **job**, follows its progress page by page, can cancel it, and fetches the text. The text comes back inline when it is short, in page ranges when it is long, by download URL over HTTP, or into a local file over stdio. Each page starts with a `--- Page N ---` line. A program can consume the tools without an LLM: [docs/tool-contracts.md](docs/tool-contracts.md) documents every typed reply, the error codes, the document JSON and the 0.3→0.4 migration.

**Status:** the stdio server and the HTTP server with upload links and a document store work (phases 01 and 02 of [the plan](docs/plans/2026-11-21-mcp-server/plan.md)), and a Docker image runs it on an NVIDIA GPU (phase 03). Agents working here follow [AGENTS.md](AGENTS.md). How it is built: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Install

Python 3.11 or 3.12 and [uv](https://docs.astral.sh/uv/). Install exactly one OCR engine build:

```bash
uv sync --extra gpu       # Paddle on an NVIDIA GPU (PaddlePaddle with CUDA 12.6)
uv sync --extra cpu       # Paddle on the CPU only
uv sync --extra docling   # Granite Docling on an NVIDIA GPU under Linux (PyTorch); see Docling below
```

uv refuses two of them together. A plain `uv sync` installs the server without an engine. A Paddle server starts, but every job fails with a message that names the commands above. The first job also downloads the OCR models, so it takes longer.

## Docling

`SCANSCRIBE_MCP_ENGINE=docling` runs every job with scanscribe's Granite Docling engine instead of Paddle. Docling reads whole pages, columns included, into headings, paragraphs, lists and tables, so a job can ask for `format=markdown`: each page starts with a `<!-- page N -->` line, then the page as Markdown. That suits tools that rebuild a chapter's structure, such as a study guide. `format=json` gives the structure itself (see JSON below). `format=text` (the default) gives page-marked text, as Paddle does.

- **Install:** `uv sync --extra docling`. A server set to `docling` without it refuses to start, naming the command.
- **GPU only:** Docling runs only on an NVIDIA GPU under Linux, with no CPU fallback. Without a usable GPU every job fails with scanscribe's message; the server keeps running. `SCANSCRIBE_MCP_DEVICE` takes `gpu` or `gpu:N`.
- **Options:** a Docling server refuses `lang` (Docling needs none) and `columns` above 1 (it reads columns itself), and `SCANSCRIBE_MCP_DEFAULT_COLUMNS` must stay 1. A Paddle server refuses `format=markdown` and `format=json`.
- **JSON:** `format=json` returns one document, `{schema_version, engine, model_revision, pages}`, written by scanscribe's own `export_document`. Each page has its `number`, `truncated` and `decode_error` flags and its `blocks`; each block has its `page`, its `order` in the page's reading order, its `kind` (`heading`, `paragraph`, `list_item`, `table`, `equation`, `caption`, `footnote`, `page_header`, `page_footer` or `picture`), its `text`, a heading's `level`, a table's `rows` and its `bbox` as fractions of the page. The kinds tell running heads, page numbers and footnotes from the body. The schema is the MCP resource `scanscribe://schemas/document-v1.json` (JSON Schema 2020-12), and `get_ocr_result` names it in its `schema` field. A page range, or a result cut to fit `SCANSCRIBE_MCP_MAX_INLINE_CHARS`, is still one document holding the pages returned; unlike text, a whole JSON result too long to fit comes back cut, with the next `first_page`. Over HTTP the result is stored as `ocr-<job id>.json`.
- **Flagged pages:** a finished job lists `truncated_pages` (cut off at the model's output limit; the text may be incomplete) and `unreadable_pages` (the model's output couldn't be read; the page is empty). Check those pages in the source.
- **Batches:** Docling reads up to 4 pages at a time. A cancel stops after the batch being read, and `SCANSCRIBE_MCP_PAGE_TIMEOUT_S` (600 s) times a whole batch, about 90 s at most on an RTX 3060 for pages that run to the output limit.
- **Model:** the first job downloads the model's weights (about 1.2 GB) from Hugging Face into its cache (`HF_HOME`). Pages never leave the machine. With the model cached, `HF_HUB_OFFLINE=1` forbids any download.

## Use it from Claude Code (stdio)

```bash
claude mcp add scanscribe -- uv run --directory /path/to/scanscribe-mcp scanscribe-mcp
```

Then ask the agent to OCR a PDF or a folder of page images by its absolute path. Over stdio, the server reads and writes files on your machine, so give it absolute paths.

## Run it over HTTP

```bash
export SCANSCRIBE_MCP_TOKEN="$(openssl rand -hex 32)"
uv run scanscribe-mcp --mode http --port 8302
claude mcp add --transport http scanscribe http://localhost:8302/mcp \
  --header "Authorization: Bearer $SCANSCRIBE_MCP_TOKEN"
```

Over HTTP the server never reads or writes a path the client names. Files arrive through upload links instead:

1. The agent calls `create_upload_link` and gets a short-lived link and an `upload_id`.
2. The user opens the link in a browser and drops the page images, a PDF or a zip, or the agent's shell uploads them with `curl -F file=@pages.zip <link>`.
3. The agent calls `start_ocr_job(upload_id=...)`, follows the job, and gets the text with `get_ocr_result`. The reply has a download URL for the whole text.

`/mcp` needs the bearer token, and the server refuses to start over HTTP without one unless you pass `--no-auth`. The upload link is the only credential an upload needs, so never hand out the token. Set `SCANSCRIBE_MCP_PUBLIC_BASE_URL` when clients reach the server through a proxy or another host name, because the links and download URLs are built from it.

| Route | Auth | What it does |
| --- | --- | --- |
| `POST /mcp` | bearer token | The MCP endpoint (streamable HTTP) |
| `GET /upload/<token>` | the link | A browser form for the upload |
| `POST /upload/<token>` | the link | Multipart upload in field `file`. Answers 404 once the link is expired, used up or closed, 413 past a size limit, 400 for an empty file. Stores the request's files only when all of them have arrived |
| `GET /documents/<id>/<filename>` | the random id | Downloads a stored document: a result, or an upload |

## Run it in Docker on an NVIDIA GPU

Needs Docker with Compose, an NVIDIA driver on the host, and the [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html), so containers can reach the GPU. The image installs the `gpu` extra; its PaddlePaddle wheels bring their own CUDA libraries, and the host brings only the driver.

```bash
cp .env.example .env    # then set SCANSCRIBE_MCP_TOKEN: openssl rand -hex 32
scripts/stack.sh start paddle --build
claude mcp add --transport http scanscribe http://localhost:8302/mcp \
  --header "Authorization: Bearer <the token from .env>"
```

`scripts/stack.sh` wraps the Compose commands for both engines:

| Command | What it does |
| --- | --- |
| `scripts/stack.sh start [paddle\|docling] [--build]` | Starts the server and waits up to 60 s for it to answer. Without an engine it takes the last one used, else Paddle |
| `scripts/stack.sh stop` | Stops the container; the volumes and the container stay |
| `scripts/stack.sh restart [paddle\|docling] [--build]` | Stops, then starts |
| `scripts/stack.sh status` | Shows the container's state, its engine, whether it reaches the GPU, and whether the server answers. Exits with 1 when the server isn't up |
| `scripts/stack.sh logs` | Follows the logs |

`start` and `restart` use the image that exists and apply changes to `.env`. Pass `--build` after changing code or dependencies. The first build of an engine downloads several GB; later ones reuse the cached layers and packages.

The server listens on port 8302. Compose refuses to start without `SCANSCRIBE_MCP_TOKEN`. `SCANSCRIBE_MCP_HOST_PORT` changes the host port, and upload links and download URLs follow it; set `SCANSCRIBE_MCP_PUBLIC_BASE_URL` when clients reach the host by another name or through a proxy. `SCANSCRIBE_MCP_MEM_LIMIT` sets the memory limit (default `16g`).

Compose passes only these settings to the container, from `.env` or the shell:

- always: `SCANSCRIBE_MCP_TOKEN`, `SCANSCRIBE_MCP_PUBLIC_BASE_URL`, `SCANSCRIBE_MCP_LANGS` (default `en`), and `SCANSCRIBE_MCP_DEVICE`, which defaults to `gpu:0` here, so a container that can't see the GPU fails its jobs instead of running them on the CPU;
- when set: `SCANSCRIBE_MCP_DEFAULT_LANG`, `SCANSCRIBE_MCP_MAX_PAGES`, `SCANSCRIBE_MCP_PAGE_TIMEOUT_S`, `SCANSCRIBE_MCP_RETENTION_DAYS`, `SCANSCRIBE_MCP_MAX_FILE_BYTES`, `SCANSCRIBE_MCP_MAX_UPLOAD_BYTES`, `SCANSCRIBE_MCP_UPLOAD_LINK_TTL_S` and `SCANSCRIBE_MCP_UPLOAD_LINK_MAX_FILES`;
- with the Docling override, when set: `HF_HUB_OFFLINE` (see [below](#with-the-docling-engine)).

Any other variable in `.env` doesn't reach the container; add it to `environment` in `docker-compose.yml`. The storage paths, PaddleX's model cache and the port are fixed in the image; the Docling override sets the Hugging Face cache (`HF_HOME`).

Two named volumes keep data across container restarts and rebuilds:

| Volume | Mounted at | Holds |
| --- | --- | --- |
| `documents` | `/data` | Uploads and results (`/data/documents`) and job folders (`/data/work`), on one filesystem so uploaded images are hard-linked into job folders |
| `models` | `/cache` | The OCR models PaddleX downloads at the first job (`/cache/paddlex`, about 130 MB for English) and, with the Docling override, the Docling weights (`/cache/huggingface`, about 1.2 GB), so later containers don't download them again |

`docker compose down` keeps both volumes; `docker compose down -v` deletes them, with every stored document.

**A hung job.** When a page takes longer than `SCANSCRIBE_MCP_PAGE_TIMEOUT_S`, the server fails the job and exits with code 70, and `restart: unless-stopped` starts it again. The restart forgets jobs and upload links, which live in memory, so agents start the job again; stored documents stay. A healthcheck polls the HTTP port every 30 s.

### With the Docling engine

`docker-compose.docling.yml` builds the same image with the `docling` extra instead of `gpu`, tags it `scanscribe-mcp:docling`, and sets `SCANSCRIBE_MCP_ENGINE=docling` (see [Docling](#docling)). Port, token, volumes and the other settings are the Paddle service's.

```bash
scripts/stack.sh start docling --build
```

The commands below call Compose directly, with both files:

```bash
DOCLING="-f docker-compose.yml -f docker-compose.docling.yml"
```

- **Driver:** PyTorch's CUDA 13.2 libraries come inside the image, so the host needs NVIDIA driver 580 or later: CUDA 13.x runs on any R580+ driver through CUDA's minor version compatibility, and R595 is CUDA 13.2's own branch. `nvidia-smi` shows the driver version. Paddle's image needs only CUDA 12.6.
- **Weights:** the model's weights (about 1.2 GB) are kept in `/cache/huggingface` on the `models` volume (`HF_HOME`), so only the first container downloads them. To fetch them before the first job: `docker compose $DOCLING run --rm scanscribe python -c "import scanscribe; scanscribe.load_document_engine(None)"`.
- **Offline:** once the weights are cached, set `HF_HUB_OFFLINE=1` in `.env` and run `docker compose $DOCLING up -d`, which recreates the container with it (`docker compose restart` keeps the old settings); the container then never contacts Hugging Face, and a missing model fails the job with a message saying so.
- **Removing the weights:** `docker compose $DOCLING run --rm scanscribe hf cache rm -y model/ibm-granite/granite-docling-v2-500m` (add `--dry-run` first to see what it would delete). Deleting the `models` volume removes them too, with Paddle's models.
- **Switching engines:** `scripts/stack.sh start paddle` or `scripts/stack.sh start docling`. Both setups run the same `scanscribe` service, so switching recreates the container and forgets running jobs and upload links. Let jobs finish first. Stored documents stay.

## Tools

By default the server advertises its tools through discovery: a new client sees only `search_tools`, `call_tool` and `get_instructions`, and reaches the six tools below by searching first (`get_instructions` carries the workflow guidance; over HTTP the initialize-time text also keeps the token rule). Set `MCP_TOOL_DISCOVERY=eager` (`--tool-discovery eager`) to advertise the full list as before. `MCP_TOOL_SEARCH_MAX_RESULTS` (default 5) caps one `search_tools` result set.

Every tool advertises a typed `outputSchema`; a deterministic client can validate each reply against it and branch on failures by code. See [docs/tool-contracts.md](docs/tool-contracts.md) for the full reply schemas, the error codes and the document-JSON consumption paths.

| Tool | Arguments | What it does |
| --- | --- | --- |
| `start_ocr_job` | exactly one of `input_path` (stdio), `upload_id` or `document` (HTTP); optional `lang`, `dpi`, `columns` (Paddle), `format` (`text`, or `markdown` or `json` on Docling) | Checks the input and options and queues a job. Returns its `job_id` at once. From an `upload_id` the job takes the link's files and the link closes; starting again on the same `upload_id` reads the same files. A `document` is the id of an uploaded PDF or zip. |
| `get_ocr_job` | `job_id`, `wait_s` (0-60, default 0) | The job's state, and for a running job its step, page, total, seconds on the current page and device. A succeeded Docling job adds `truncated_pages` and `unreadable_pages`. Returns as soon as the job ends, or after `wait_s`. |
| `cancel_ocr_job` | `job_id` | Cancels a queued job at once, and a running job before its next page (on Docling, after the batch being read). A finished job keeps its state. |
| `get_ocr_result` | `job_id`, optional `first_page`, `last_page`, `output_path` (stdio) | The text, Markdown or JSON of a succeeded job, with Docling's flagged pages. The whole text is inline when it fits in `SCANSCRIBE_MCP_MAX_INLINE_CHARS`; JSON comes back as one document cut to fit, with `schema` naming its schema resource. A page range is cut at a page boundary to fit, and the reply names the next `first_page`. Over HTTP the reply also has the result's document id and download URL. `output_path` (absolute, in an existing folder) writes the whole text to that file, replacing it. |
| `create_upload_link` | optional `max_files` (1-200, default `SCANSCRIBE_MCP_UPLOAD_LINK_MAX_FILES`) | HTTP only. A short-lived, upload-only link, the `upload_id` that goes with it, and the curl commands to use it. |
| `check_upload` | `upload_id`, `wait_s` (0-60, default 0) | HTTP only. The files that arrived, with names, sizes and document ids, and how many uploads are still in progress. Waits up to `wait_s` for a first file and for running uploads to end. |

- **Job states:** `queued`, `running`, `succeeded`, `failed`, `cancelled`, `expired`.
- **Steps of a running job, in order:** `checking pages`, `loading engine`, `recognizing`.
- **Input:** a folder is read as page images (`.png .jpg .jpeg .tif .tiff .bmp .webp`, not hidden), in natural file-name order (`p2` before `p10`). Any other file is read as a PDF.
- **Uploads:** one link's files must be one PDF, one zip of page images, or page images with distinct names; hidden files and other files (`.DS_Store`, `Thumbs.db`) are skipped. A zip may hold only page images, in folders or not; its folders are dropped, so two pages may not share a name. Entries that leave the zip's folder, symbolic links and nested zips fail the job before any OCR.

**One job at a time.** The OCR engine and the PDF renderer can't safely run twice in one process. So one worker thread runs the jobs, in the order they were started, and the others wait in the queue. The engine loads at the first job and again only when a job asks for a different language (Paddle) or after an engine error. Jobs live in memory, so a restart forgets them.

## Configuration

Environment variables, also read from a `.env` file (see `.env.example`). The kit's `MCP_TRANSPORT` (`stdio` by default), `MCP_HOST`, `MCP_PORT` and `MCP_AUTH_ENABLED` choose the transport; `MCP_TOOL_DISCOVERY` (`dynamic` by default, `eager` lists every tool) and `MCP_TOOL_SEARCH_MAX_RESULTS` (`5`) control how tools are advertised. Variables marked HTTP have no effect over stdio, which writes nothing to disk but `output_path`.

| Variable | Default | Meaning |
| --- | --- | --- |
| `SCANSCRIBE_MCP_ENGINE` | `paddle` | OCR engine of every job: `paddle`, or `docling` (needs the `docling` extra and an NVIDIA GPU on Linux; see [Docling](#docling)) |
| `SCANSCRIBE_MCP_LANGS` | `en` | OCR languages a job may ask for, comma-separated |
| `SCANSCRIBE_MCP_DEFAULT_LANG` | first of `LANGS` | Language of a job that names none |
| `SCANSCRIBE_MCP_DEFAULT_DPI` | `200` | Resolution of PDF pages when a job names none |
| `SCANSCRIBE_MCP_DEFAULT_COLUMNS` | `1` | Text columns per page when a job names none |
| `SCANSCRIBE_MCP_DEVICE` | unset | Engine device, e.g. `gpu:0` or `cpu`; unset means the GPU if there is one, else the CPU |
| `SCANSCRIBE_MCP_MIN_DPI`, `SCANSCRIBE_MCP_MAX_DPI` | `72`, `400` | The `dpi` a job may ask for |
| `SCANSCRIBE_MCP_MAX_COLUMNS` | `8` | The most `columns` a job may ask for |
| `SCANSCRIBE_MCP_MAX_PAGES` | `500` | Most pages in one job |
| `SCANSCRIBE_MCP_MAX_PAGE_PIXELS` | `100000000` | Largest PDF page, in pixels at the job's dpi; a larger page fails the job before anything is rendered |
| `SCANSCRIBE_MCP_PAGE_TIMEOUT_S` | `600` | A page that takes longer fails its job. Queued jobs fail too. Over stdio the server refuses new jobs until it is restarted; over HTTP it exits with code 70, so its supervisor restarts it |
| `SCANSCRIBE_MCP_MAX_QUEUED` | `20` | Most jobs waiting at once |
| `SCANSCRIBE_MCP_QUEUE_TIMEOUT_S` | `3600` | A job that waits longer in the queue expires without running |
| `SCANSCRIBE_MCP_JOB_RETENTION_S` | `86400` | How long a finished job stays listed |
| `SCANSCRIBE_MCP_MAX_INLINE_CHARS` | `50000` | Longest text `get_ocr_result` returns inline |
| `SCANSCRIBE_MCP_ALLOW_LOCAL_PATHS` | `true` | `false` turns off `input_path` and `output_path` over stdio. Over HTTP they are never accepted |
| `SCANSCRIBE_MCP_TOKEN` | unset | HTTP. The bearer token `/mcp` requires; without it the HTTP server won't start unless you pass `--no-auth` |
| `SCANSCRIBE_MCP_PUBLIC_BASE_URL` | `http://localhost:<MCP_PORT>` | HTTP. Base of upload links and download URLs; set it behind a proxy or in Docker |
| `SCANSCRIBE_MCP_OUTPUT_DIR` | `data/documents` | HTTP. The document store: uploads and results, one folder per random id |
| `SCANSCRIBE_MCP_WORK_DIR` | `data/work` | HTTP. Job folders for uploaded images and unpacked zips, deleted when each job ends. One server per folder: a second one refuses to start |
| `SCANSCRIBE_MCP_RETENTION_DAYS` | `7` | HTTP. Stored documents older than this are deleted, checked hourly, except those a queued or running job reads |
| `SCANSCRIBE_MCP_MAX_FILE_BYTES` | `209715200` (200 MiB) | HTTP. Largest uploaded file |
| `SCANSCRIBE_MCP_MAX_UPLOAD_BYTES` | `2147483648` (2 GiB) | HTTP. Most bytes all files of one link may hold, and most bytes one zip may unpack to |
| `SCANSCRIBE_MCP_UPLOAD_LINK_TTL_S` | `600` | HTTP. How long a link accepts new uploads; an upload that began in time may finish later |
| `SCANSCRIBE_MCP_UPLOAD_LINK_MAX_FILES` | `100` | HTTP. `max_files` of a link that names none; above 200 the server refuses to start |
| `SCANSCRIBE_MCP_UPLOAD_LINK_MAX_ACTIVE` | `100` | HTTP. Most upload links open at once |

## Privacy

Logs go to stderr. They name jobs by id and inputs by kind, size and page count, never by file name, and they never hold recognized text, error messages or upload tokens; uvicorn's access log is off, because request paths hold tokens and document ids. Error messages name your input as you gave it (an uploaded page by its file name), never a path on the server. Over HTTP, `meta.json` next to each stored document holds options and counts, never text.

## Development

```bash
uv sync --locked
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest
uv run .agents/sync_agents.py --check
```

The tests use a fake OCR engine and a real `fastmcp.Client`. They need no GPU and no PaddlePaddle, and they fail if `paddle` or `paddleocr` is ever imported.
