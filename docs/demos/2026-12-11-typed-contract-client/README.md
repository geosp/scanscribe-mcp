# Typed contract client check

R4 of plan [2026-12-11-typed-tool-contracts](../../plans/2026-12-11-typed-tool-contracts/plan.md):
a deterministic program drives a whole OCR job through the tools' contracts, with no LLM and no
parsing of text. `check_client.py` follows mcp-service-kit's tested client recipe — mode detection,
exact-name search, schema fetch, a direct or proxied call, and `jsonschema` validation of non-error
results only — and branches on failures by `isError` and `error.code`. An `output_validation_failed`
from `start_ocr_job` is reconciled from the job id in `error.details.structured_content`, never
retried blindly. The full contract is in [docs/tool-contracts.md](../../tool-contracts.md).

`make_pages.py` draws small self-made page images for a job; nothing here holds book material.

## Run it (generated inputs, no book text)

Make a few pages, then run the client. Nothing is OCR'd into this record.

```bash
uv run docs/demos/2026-12-11-typed-contract-client/make_pages.py /tmp/contract-pages 3
```

stdio (Paddle), both discovery modes — the discovery mode belongs to the **server**, so set it in the
`--command`, and the client's `--mode` must match it (a mismatch is reported, not silently followed):

```bash
uv run docs/demos/2026-12-11-typed-contract-client/check_client.py \
  --transport stdio --mode eager \
  --command "uv run scanscribe-mcp --tool-discovery eager" --pages /tmp/contract-pages
uv run docs/demos/2026-12-11-typed-contract-client/check_client.py \
  --transport stdio --mode dynamic \
  --command "uv run scanscribe-mcp --tool-discovery dynamic" --pages /tmp/contract-pages
```

HTTP (Docling) with a `format=json` job, which also validates the document JSON against the served
schema and fetches the stored artifact:

```bash
export SCANSCRIBE_MCP_TOKEN="$(openssl rand -hex 32)"
SCANSCRIBE_MCP_ENGINE=docling uv run scanscribe-mcp --mode http --port 8302 &
uv run docs/demos/2026-12-11-typed-contract-client/check_client.py \
  --transport http --mode dynamic --url http://localhost:8302/mcp \
  --engine docling --format json --pages /tmp/contract-pages
```

## What CI already covers

The same code paths run in CI without a GPU, on fake engines, over both transports and both discovery
modes (`tests/test_demo_contract_client.py`): the command-line entry point (`main`) is driven end to
end on stdio and HTTP in both modes and a client/server mode mismatch is checked; and separately a
whole Paddle job runs against the in-process fake, a real stdio subprocess, and a real HTTP server (the
upload-link flow); a Docling `format=json` job over HTTP whose inline text and stored artifact are both
validated against the served schema (R7); and the reconciliation against a throwaway server whose
`start_ocr_job` reply breaks its own schema (R4).
What CI cannot do is run the **real** engines — that is the live GPU check below. See R9 of the plan.

## Record (owner-only, task 3.1)

A GPU live check is run on the owner's machine by the owner or a delegate, who signs this.

- **Result:** pending — the owner or their delegate runs the commands above on the GPU and records
  pass/fail here. Do not record a result until the run has been made.
- **Machine:** _GPU model, OS, CUDA driver._
- **Versions:** _the commit checked; scanscribe-mcp, mcp-service-kit, FastMCP._
- **Who ran it:** _owner, or the agent the owner delegated to._
- **Commands:** _the exact commands above, with the real engine._
- **Observations:** _the client's stdout: mode detected, job id reconciled-or-not, page counts, and
  that every reply validated. No recognized text._
