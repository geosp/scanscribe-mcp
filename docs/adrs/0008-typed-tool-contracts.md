---
status: accepted
date: 2026-12-12
supersedes: null
plan: docs/plans/2026-12-11-typed-tool-contracts
---

# ADR-0008: Typed tool contracts — object `outputSchema`s from reply models and an additive-only error-code set

## Context

Clients — an LLM or a deterministic program — call these MCP tools and must be able to rely on the shape of each reply and to branch on failures without reading prose. Before this, every tool returned a hand-built `ToolResult` with no advertised schema, and branchable failures were plain `ValueError`s whose message is not stable and, being a raise, cannot carry structured data. Two forces pulled against each other: keep the hand-built content blocks (the summary text and `get_ocr_result`'s raw-text block) *and* publish a machine-checkable contract; and give failures a code although a raise carries no `structuredContent`.

Rejected alternatives:

- **Returning the model directly:** FastMCP then regenerates the content from the dump — the summary prose and the raw-text block are lost and absent fields appear as nulls.
- **`model | ToolResult` unions:** a `ToolResult`-declared tool gets no schema at all.
- **A per-tool `try/except` handler:** diverges from the one reply producer and drifts between tools.
- **A code inside the success schema:** failures would read as successes.

## Decision

Every tool's advertised `outputSchema` is derived from a shared `models.py` reply model (`model_json_schema()`), declared with an explicit `output_schema=` while the handler still returns a crafted `ToolResult`; replies are dumped `mode="json", exclude_unset=True` so key presence stays exactly as it was. Branchable, caller-facing service failures become `ValueError` subclasses that carry a stable code (the service stays MCP-free per ADR-0004), and one shared mapper in `results.py` turns a mapped exception into a *returned* `isError` `ToolResult` whose `structuredContent` is `{"error": {code, message, details?}}`. The error-code set is versioned: **codes are added, never removed, and clients branch on `code`, never on text.** `docs/tool-contracts.md` documents both halves, generated from the models.

## Consequences

- Clients can validate every successful reply against an advertised schema and branch on a stable code for every branchable failure; strict clients that validate structured content begin to work here.
- Adding a tool or a reply field means adding or extending a reply model, and the schema follows; the drift guard in the tests keeps `docs/tool-contracts.md` and the emitted codes equal.
- The error-code list is a frozen compatibility surface: renaming or removing a code is breaking, and a new branchable failure gets a new code. The code set is pinned against `errors.py` by a test.
- The success schema and the OCR document stay separate: `get_ocr_result`'s `format=json` document is still the separate served schema resource of ADR-0007, not the reply `outputSchema`.
- Engine and worker failures are not codes — they end the job as `state: failed` with error text on a successful reply, where clients branch.
