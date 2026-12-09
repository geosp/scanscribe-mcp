<!-- Re-typed by the coordinator: plan-tool.py save-report refused (the report arrived as a hand-back message, not the transcript result). -->

I read only /home/geo/develop/projects/scanscribe-mcp/docs/plans/2026-12-09-docling-engine/plan.md. For Pass 1 my first read stopped at line 40, which covered the Summary (lines 13-29) and the first part of "Why" and "What changes". I didn't use those extra lines in the Pass 1 answer.

## From the Summary
The server gains a second OCR engine, Docling, by upgrading its scanscribe dependency to v0.3.0. A server set to `SCANSCRIBE_MCP_ENGINE=docling` reads whole pages and can return Markdown, JSON or HTML instead of only page-marked text, and each job chooses its output format. The reason is better input for "study tools", especially from two-column pages. Paddle stays the default and is meant to behave exactly as before, and a second compose file builds a Docling Docker image that keeps its model weights on the existing `models` volume. The main risk is that Docling needs a GPU and is slow on hard pages. The plan handles this by refusing requests Docling can't serve and by making the watchdog's time budget cover a whole batch of pages.

## From the whole plan
The plan upgrades scanscribe to v0.3.0 and adds a `docling` install extra that can't be installed alongside `cpu` or `gpu`. A server-wide setting picks Paddle or Docling, and a Docling server loads its engine once per process. `start_ocr_job` gains a `format` argument, and Paddle accepts only `text`. A Docling server refuses `columns>1` and any explicit `lang`. Finished Docling jobs report the pages Docling flagged as truncated or unreadable. One Dockerfile with an `EXTRA` build argument, plus `docker-compose.docling.yml`, builds a GPU image that caches its weights on the `models` volume. The motivation is that Paddle reads two-column pages straight across and returns flat lines, so the downstream `study-book-chapter` has to rebuild headings and tables itself.

## How the existing system works, per this plan
It is an MCP server with job tools: `start_ocr_job`, `get_ocr_job` and `get_ocr_result`. A single OCR worker per process gets its engine from an injected factory (ADR-0001) and runs Paddle through `load_engine`, `ocr_source` and `format_pages`. Results are page-marked text. They come back inline up to `SCANSCRIBE_MCP_MAX_INLINE_CHARS`, or are written to `output_path` or an HTTP document store. Jobs accept `columns`, `lang` and a page range, and a progress callback (`on_page`) drives progress reporting, cancellation and a per-page watchdog timeout (`SCANSCRIBE_MCP_PAGE_TIMEOUT_S`, apparently 600 s). The server runs in Docker on `python:3.12-slim` with NVIDIA GPU wheels and a `models` volume (ADR-0003), and installs use uv with mutually exclusive `cpu` and `gpu` extras.

## Summary vs plan
- Major (Summary vs R6): Flagged-page reporting is a new API field on two tools (it appears in What changes and Impact), but the Summary never mentions it.
- Major (Summary vs R4): "A job then picks its output format" suggests any job can do this. In fact a Paddle server accepts only `text`.
- Major (Summary, main risk vs Risks): The Summary's main risk is "GPU-only and slow". The Risks section never mentions speed. It lists the host driver required by the CUDA 13.2 wheels, lock growth and token-cap truncation instead. The driver risk is arguably the biggest operational risk, and the Summary leaves it out.
- Major (Summary "far better input... two-column pages" vs Non-goals and R5): This is stated as fact, but scoring Docling on real pages is a non-goal. It also seems to conflict with R5, where a Docling server refuses `columns=2`. The plan never says that Docling handles columns on its own.
- Nit (Summary): The extra is described as "adds a `docling` extra" without saying it is mutually exclusive with cpu/gpu (R2). That exclusivity is the key constraint.
- Nit (Summary): It doesn't say the server refuses to start if the chosen engine's extra is missing (D1).
- Nit (Summary): "the watchdog's budget covers a whole batch" reads as a new mechanism. D4 says the watchdog is unchanged.

## Sections I couldn't paraphrase
None I couldn't paraphrase at all. D4 comes close: I can repeat what it says, but its mechanism doesn't explain the behaviour R7 promises (see item 6). It also defers its reasoning to notes.md#d4. D2 likewise defers its details to notes.md#d2.

## Undefined project-specific terms
- Major: "the manual check" (R9, Assumptions, Risks). It is never described: what it runs, who runs it, or which pages it uses ("self-made pages"). R9's Given/When is circular because it is defined by itself.
- Major: watchdog, `on_page`, and how progress and cancel work today (D4, Summary). D4 depends on them, but they aren't explained.
- Major: `DocumentResult`, `load_document_engine`, `extract_source`, `export_document`, and `load_engine`/`ocr_source`/`format_pages` (mermaid diagram, R3, R4, D2). These are scanscribe APIs used without any description.
- Nit: "study tools" / `study-book-chapter`. It's unclear what they are, or whether they belong to this repo.
- Nit: the `columns` and `lang` job parameters (R5), and their current meaning and defaults.
- Nit: "page-marked text" (Summary).
- Nit: `output_path`, "HTTP store" (D2).
- Nit: the `models` volume and where it is mounted (`/cache`?) (Summary, R8, Impact).
- Nit: the `conflicts` rule, which is uv-specific (What changes).
- Nit: `reviews.md`, and "without book text" (R9).
- Nit: "token cap", whose value is never given (Terms, Risks).
- Nit: cu126, presumably the current Paddle image's CUDA (Risks).
- Nit: "the Paddle compose file", which is never named (Rollout).
- Nit: ADR-0001 and ADR-0003, which are only summarised in a single line each (Links).
- Nit: `SCANSCRIBE_MCP_MAX_INLINE_CHARS` and `SCANSCRIBE_MCP_PAGE_TIMEOUT_S`, whose current defaults aren't stated. "600 s" appears only in D4.

## Disconnects
- Major (D4 vs R7): D4 says `on_page` fires "as pages join a batch", which is before they are read. R7 says the timeout covers one batch and that a cancel stops after the batch being read. If the callback fires per page at join time, it doesn't explain how the existing per-page watchdog ends up timing a whole batch, or where the cancel check happens. The reasoning is in notes.md#d4.
- Major (R4, page range): Results for a page range "hold only those pages, with their own numbers". No mechanism says how an exported Markdown, JSON or HTML document is cut to a range, and D2 sends the details to notes.md. "With their own numbers" is unclear: original page numbers, or renumbered?
- Major (R6): A goal with no mechanism. No decision says where flagged pages come from (presumably `DocumentResult`), what the field is called or how it is shaped, or what Paddle jobs return for it.
- Major (R8 vs D3): The test sets `HF_HUB_OFFLINE=1`, but D3's compose environment list doesn't include it, so it's unclear whether the shipped container ever runs offline. The plan also never says that `/cache/huggingface` lies on the `models` volume. Impact implies it does.
- Major (Summary, Non-goals: GPU-only): No mechanism handles a Docling server started without a GPU. D1 checks only that the extra is installed.
- Major (D1): The startup refusal when the chosen engine's extra is missing is a mechanism no requirement covers or tests.
- Nit (R5): No reason is given for refusing `columns` and `lang`. The reader has to guess that Docling ignores them.
- Nit (Terms, Batch): "up to 4 pages" is never tied to a setting or a source. D4's "~90 s batches" has no source either.
- Nit (D3, rejected compose profile): It's unclear whether the two compose files can run at the same time, given the shared port and the shared `models` volume.
- Nit (Phases): Task counts are given (0/8, 0/4), but the plan doesn't list the tasks or link to them.
- Nit (Decision log): The section is empty with no placeholder text.

## Readability
- Nit (Summary L15-16): I had to reread "reads whole pages into structure".
- Nit (Risks, first bullet): I had to reread "wheels need a newer host driver than cu126". It compares wheels with a driver.
- Nit (D4): I had to reread "only the README explains the batch timing". It reads as if the README were the mechanism.
- Nit (R9): "its device and outcome are recorded in `reviews.md`, without book text" is hard to parse.
- Nit: No sentence is over about 40 words.
- Nit (repetition): "One engine per environment" appears in Non-goals, R2 and D1.
- Nit (repetition): "Paddle unchanged" appears in the Summary, Why, R1 and Rollout.
- Nit (repetition): "GPU-only" appears in the Summary and Non-goals.
- Nit (requirements holding several rules):
  - R3: load once, plus use `extract_source`.
  - R4: allowed formats, default, Paddle accepts text only, plus page-range slicing in a criterion that isn't in the rule text.
  - R5: `columns`, plus `lang`.
  - R7: timeout, plus cancel.
  - R8: caching, plus offline operation.
  - R10: no engine imports, plus CI unchanged.
