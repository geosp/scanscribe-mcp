# Design review (fresh reader) — `2026-12-11-typed-tool-contracts/plan.md`

Reviewer: fresh context. Read only `plan.md`; did not open `notes.md`, the kit `CONTRACT.md`, or any linked/referenced file. All findings below are from `plan.md` alone.

## From the Summary

All six MCP tools return a structured JSON payload but advertise no `outputSchema`, so a program can only read them by knowing prose documentation. The plan pins `mcp-service-kit` v0.4.0 (released today, which unblocks issue #18) and gives every tool a Pydantic-derived `outputSchema` while keeping the success payload byte-identical, plus a stable `{"error": {"code": …}}` envelope for branchable failures. The main risk, which the plan itself leads with, is that a reply model drifts from what a tool actually sends, so the new kit validator rejects a valid success as `output_validation_failed` in production.

## From the whole plan

The change makes each of the six tools a "typed tool" that advertises an `outputSchema`, so the newly-pinned `mcp-service-kit` v0.4.0 can validate successful replies instead of trusting hardcoded client knowledge. It introduces one `models.py` of reply models that act as the single source of both the advertised schema and the structured payload (via `exclude_unset` dumps), leaving the on-the-wire success keys unchanged, and adds a stable versioned error-code envelope inside `isError: true` results for branchable failures. It is driven by a downstream consumer (`mx-knowledge`) that will consume the server through a thin adapter (issue #18 / geosp/mx-knowledge#9) and needs a machine-checkable contract, not prose. Contract tests are promised on fake engines across both discovery modes, both transports and both engines, with a live engine check recorded separately.

## How the existing system works, per this plan

Six tools each return a FastMCP `ToolResult` with crafted text content blocks and a native `structuredContent` payload; because the return is `ToolResult`, FastMCP derives no `outputSchema`, so every tool reports `outputSchema=NONE` under `tools/list`. A kit provides discovery (eager `tools/list` or dynamic `search_tools`/`call_tool`/`get_instructions`), dispatch (direct or proxied calls) and, in future, validation — but with no advertised schema it validates nothing today, so a client must hardcode each reply's shape. Failures currently come back only as `isError: true` with text, which a client cannot branch on except by parsing prose. HTTP adds bearer-token authorization, upload-only links, hidden-tool rules and size/page limits; there are two engines (Paddle and Docling), and the Docling document JSON is governed by a separately served `document-v1.json` resource. Tests run on fake engines with no GPU/Paddle/PyTorch.

## Summary vs plan

- **Major — Summary, "keeps the success wire key-for-key identical."** The plan elsewhere labels the change **BREAKING** (tools now advertise an `outputSchema` that strict clients begin validating, and error results may carry `structuredContent.error`). The Summary's "key-for-key identical" framing omits the BREAKING/additive framing, so a reader skimming the Summary would not realize clients can start rejecting them.
- **Major — Summary omits the FastMCP version cap.** The Summary mentions only pinning the kit; the plan (D1, Risks) also constrains `fastmcp>=4.2.4,<4.3` and names FastMCP-internal breakage as a risk. That dependency constraint is material to resolution and CI and is not in the Summary.
- **Nit — Summary references "issue #18's upstream prerequisite" without naming it.** The Links section clarifies the prerequisite is kit issue #3; a Summary-only reader cannot tell what "prerequisite" means.
- **Nit — Summary mermaid vs D2 on the validator/error path.** The diagram routes `R → V → C` (validator then client) for all results, while D2 states the kit validates only success payloads and passes error results through. The diagram reads as if the validator gates the error path too.
- **Nit — Summary says "verified live," Why says "verified: all six show outputSchema=NONE."** Same fact stated twice in different words (also see Readability).

## Sections I couldn't paraphrase (Blockers)

- **Blocker — Requirements, R2 (second scenario).** "Given a JSON job cut at the inline limit, when its paged reply is checked, then it validates, including `next_first_page` and `schema`." I cannot paraphrase it because the pagination mechanics (`inline limit`, `paged reply`, `next_first_page`) are never introduced anywhere in this plan — not in Terms, What changes, or any other requirement. Without an external document the scenario is not understandable.
- **Blocker — Requirements, R1 / Requirements header, "Every registered service tool."** The phrase "registered service tool" and the count "six" cannot be reconciled against the kit's own `search_tools`/`call_tool`/`get_instructions` meta-tools named in Terms. The plan never says whether the requirement and the count include those meta-tools or exclude them, so the scope of "all six carry an outputSchema" is ambiguous to a fresh reader.

(No other section was unparaphrasable; the Decisions read coherently even where they defer detail to `notes.md`.)

## Project-specific terms / components / decisions used but never explained

- **Major — "engine" / "engine fake" (Terms, R1, R2, R9, Assumptions, Risks).** Used throughout ("either engine", "both engine fakes", "fake engines") but never explained that these are the Paddle vs Docling OCR/document engines, nor that "fakes" are test stand-ins for them. A fresh reader does not know what an engine is here.
- **Major — "the kit" / `mcp-service-kit` (Summary, Why, R10, D1, D2, Links).** The central component is named constantly and given capabilities (discovery, dispatch, validation) but never introduced as a dependency/library this server is built on; no Terms entry.
- **Major — `structuredContent` (Summary, Terms indirectly, R4, Impact).** The core concept (the structured JSON part of an MCP tool result, separate from text content blocks) is assumed and never defined; the whole change hinges on it.
- **Major — `ToolResult` (Summary, What changes, D2, D3).** Heavily relied on (it is why no schema is derived today and why text blocks are preserved), but never explained as FastMCP's return type that lets a tool craft content blocks and set `structuredContent`.
- **Major — fixture / "recorded fixtures" (R2, R6, R9, Risks).** R2/R6/R9 acceptance is entirely "validate the fixtures / fixture replies recorded before the change," but the plan never says what a fixture is or where its replies come from.
- **Major — pagination vocabulary: `inline limit`, `next_first_page`, `paged reply`, `format=json` (R2, R7).** Used as the object of requirements without definition; only "document artifact" and "flagged pages" are in Terms.
- **Nit — `FastMCP` (Why, D1, D2).** Named repeatedly as the library deriving schemas, never positioned for a reader unfamiliar with it.
- **Nit — served resource / `document-v1.json` "schema resource" (R7, Impact).** "Served resource" as a mechanism is referenced but not explained.
- **Nit — "input-kind enumeration" (Assumptions).** Referenced as being pinned in task 2.1; the enumeration itself is never described.
- **Nit — HTTP error-state vocabulary: "busy link", "upload-link rules", "hidden-tool rules", "local paths disabled", "engine-option mismatch", "bad combination", "wrong transport" (D4, R8).** Condition names used without explanation of the underlying HTTP model.

## Places where the parts don't connect

- **Major — D1–D6 end in "Details: notes.md#…".** Each decision defers its rationale to an external file. D1's choice of the exact FastMCP window and D4's mapping of failures to codes only make sense with `notes.md`; the plan gives the conclusion but not the supporting detail it relies on.
- **Major — Reply models rest on an external audit (Assumptions).** "`The audit's field inventory (notes.md#audit) matches production behavior`" — the field inventory that determines every reply model (the heart of the change) lives in `notes.md#audit`, not summarized here, so R1/R2 cannot be checked against the plan alone.
- **Major — Error-code mechanism with no values (R5, D4).** Branching is the stated goal, and `unknown_job` is the only literal code given; D4 says the codes are "listed in the docs" (a new file), so the versioned code list the whole point depends on is not in the plan.
- **Major — Goal with no introduced mechanism (R2).** Validating a paged JSON reply is required, but the paging/inline-limit mechanism is never introduced anywhere in the plan, so the requirement has nothing to attach to.
- **Major — "service tool" vs meta-tools (R1).** The requirement is scoped to "registered service tools," implying a class of non-service tools (the kit's `search_tools`/`call_tool`/`get_instructions`), but the distinction is never drawn, so it is unclear what discovery-parity (R3) and typed-schema (R1) mean for the meta-tools themselves.
- **Nit — R10's "the guide's pre-check" (R10).** The semantics of the pre-check (what counts as "no result is rejected", and across which replies) are deferred to the external kit migration guide.
- **Nit — R4 "the example client" / D5 "contract_client.py recipe".** R4 treats the example client as the thing that must succeed, but it is built later (phase 03) from an external kit recipe that is not described.

## Readability

- **Nit — Summary, sentence 2 (33+ words).** "This plan pins mcp-service-kit v0.4.0 (published today, which closes issue #18's upstream prerequisite), gives every tool a Pydantic-model-derived outputSchema, and keeps the success wire key-for-key identical." — three clauses plus a parenthetical; had to reread.
- **Nit — D2, first sentence (~35 words) and R2 scenario 2.** Dense nesting of parentheticals and a semicolon split; re-read to resolve "raw-text block" and `model_json_schema()`.
- **Nit — Summary vs Why, "verified" fact twice.** "none advertises an outputSchema (verified live)" and "all six show outputSchema=NONE" state the same fact in two places.
- **Nit — kit "published today / shipped today."** The v0.4.0-shipped-today fact is repeated in Summary, Why and Links.
- **Nit — R3 and R5 (second bullet) duplicate a fact.** "proxied call equals direct call" (R3) and "the proxied result carries the same flag and code as the direct one" (R5) restate the same equality.
- **Major — R8 holds several rules in one requirement.** Bearer-token auth, hidden-tool rules, upload-link rules, stdio trust and size/page limits are five distinct guarantees under a single "untouched" heading.
- **Major — R4 bundles multiple rules.** Finding by exact name, taking schemas, calling in either mode, validating `structuredContent`, and branching on failures are all crammed into one requirement with one Given/When/Then.
- **Nit — R2 has two assertions (empty/unreadable page, and paged JSON at the inline limit) under one requirement.**
- **Nit — R5 has two scenarios (unknown job; mapped failure via `call_tool`) under one requirement.**
