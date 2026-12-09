# Notes · Upgrade scanscribe to v0.3.0 and offer the Docling engine

## Sources

- scanscribe `v0.3.0`, `docs/integration.md`: the three-extra `conflicts` rule, the Paddle and
  Docling call paths side by side, batch-level cancellation, the flags to report.
- scanscribe `v0.3.0` README, "Granite Docling": weights (~1.2 GB) go to the Hugging Face cache
  (`HF_HOME`); `HF_HUB_OFFLINE=1` forbids downloads; `hf cache rm model/ibm-granite/granite-docling-v2-500m`
  removes them.

## d2

`PageResult.number` carries each page's number, so a page range is exported by building a
`DocumentResult` with the chosen pages and passing it to `export_document`. Markdown, JSON and
HTML keep the right numbers that way. The `text` writer numbers pages by position from 1, so a
Docling `text` range is rendered with the server's own `page_block` over each page's block texts,
as Paddle ranges already are.

## d4

`extract_source` calls `on_page` as each page joins a batch of 4, then reads the batch. The gap
between two progress calls, which the watchdog times, is therefore one batch: at most about 90 s
on an RTX 3060 when a page runs to the token cap. The default `SCANSCRIBE_MCP_PAGE_TIMEOUT_S`
(600 s) already covers that. A cancel raised from `on_page` stops before the next batch.
