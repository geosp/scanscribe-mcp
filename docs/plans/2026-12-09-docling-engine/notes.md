# Notes · Upgrade scanscribe to v0.3.0 and offer the Docling engine

## Sources

Checked in scanscribe's repository at tag `v0.3.0` on 2026-12-09:

- `docs/integration.md`: the three-extra `conflicts` rule; "The `docling` extra needs no index of
  its own: PyTorch comes from PyPI, whose Linux wheels bundle CUDA". So task 1.1 copies no index or
  source for PyTorch; the existing paddlepaddle-cu126 index and source stay.
- `src/scanscribe/engine.py`: `load_document_engine(device, *, on_device=None)`, like
  `load_engine` without `lang`. Raises `EngineMissingError` without the extra, `InputError` with
  no usable GPU. The Docling stack is imported only there (`torch`, `torchvision`,
  `transformers`, `docling_core`).
- `src/scanscribe/docling_engine.py` `resolve_device`: accepts `gpu` or `gpu:N`, default `gpu:0`,
  and maps it to PyTorch's `cuda:N` itself. So compose's `gpu:0` default works for both engines.
- `src/scanscribe/api.py` and `src/scanscribe/output.py` import only scanscribe's own modules, so
  `extract_source` and `export_document` run in CI with a fake engine and no extras.
- `PageResult` has `number`, `blocks`, `truncated`, `decode_error`, `markdown`.
- README "Granite Docling": weights ~1.2 GB in the Hugging Face cache (`HF_HOME`);
  `HF_HUB_OFFLINE=1` forbids downloads; `hf cache rm model/ibm-granite/granite-docling-v2-500m`
  removes them.

## d2

scanscribe's writers join per-page blocks with one blank line:

- text: `--- Page N ---` and the page's lines, where a Docling page's lines are its blocks' texts
  in reading order, split on newlines;
- Markdown: `<!-- page N -->`, a blank line, the page's Markdown (nothing for a page with none),
  and a final newline after the last page.

So the worker renders each page into one block string, using the same rules, and the existing
range code (`OcrService.result`) slices and cuts to `MAX_INLINE_CHARS` at page boundaries for both
formats. A test checks that the joined blocks equal `export_document(result, format)`, so the
server can't drift from scanscribe. Rendering per page directly, instead of exporting sub-results,
also keeps the real page numbers, which the `text` writer would renumber from 1.

## d4

`extract_source` calls `on_page` as each page joins a batch of 4, then reads the batch. The gap
between two progress calls, which the watchdog times, is therefore one batch: at most about 90 s
on an RTX 3060 when a page runs to the token cap (scanscribe README, "Docling evaluation"). The
600 s default covers that. The watchdog message names the batch's pages, from the last page
reported and the engine's `batch_size`.
