# Notes · JSON output with its schema for Docling jobs

## Sources

Checked against the installed scanscribe `v0.3.0` (`.venv/.../scanscribe/output.py`, `results.py`):

- `export_document(result, "json")` writes `{schema_version: 1, engine, model_revision, pages}`
  with `json.dumps(document, ensure_ascii=False, indent=1) + "\n"`.
- Each page is `{number, truncated, decode_error, blocks}`; each block is
  `{page, order, kind, text, level, rows, bbox}`, where `level`, `rows` and `bbox` are `null` when
  unset, `rows` is a list of string lists (`[]` for a table with no rows) and `bbox` is
  `[left, top, right, bottom]` fractions.
- The page number is `page.number`, not renumbered, so a one-page export keeps the real number.
- `SCHEMA_VERSION` lives in `scanscribe.output` and isn't in `__all__`; `BlockKind`,
  `DocumentResult`, `PageResult`, `Block`, `BBox` and `export_document` are.
- `jsonschema` 4.26.0 is already in `uv.lock` through another dependency.

## D2 · Wrapping and cutting

A wrapped document of pages `p[a..b]` is `json.dumps({**header, "pages": [...]},
ensure_ascii=False, indent=1) + "\n"`. Its length isn't the sum of the page strings, because
`indent=1` nests each page one level deeper than in its own export. The cut therefore measures
the serialized wrapper: add pages one at a time while the document stays within the limit.
Re-serializing the whole document per page is quadratic; with `MAX_PAGES` pages it is still well
under a second, but the implementation may instead add each page's nested length plus the
separator, checked against a full serialization in a test.
