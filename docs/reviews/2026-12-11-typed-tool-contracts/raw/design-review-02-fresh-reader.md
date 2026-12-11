# Fresh-Reader Design Review — `2026-12-11-typed-tool-contracts/plan.md`

Reviewer context: none. I read only `plan.md` and opened nothing it links to.

## From the Summary (Pass 1)

The change adds a machine-readable `outputSchema` to each of the server's six MCP tools, derived from new Pydantic "reply models," and returns a stable `{"error": {"code": …}}` envelope on failures — while leaving the actual success reply bytes unchanged. It does this because today every handler returns a raw `ToolResult`, so FastMCP derives no schema and a client can only consume replies by hardcoding shapes learned from prose; a downstream consumer needs typed contracts. The main risk is that even though replies stay byte-identical, the change is still "additive-BREAKING": once a schema is advertised, strict clients begin validating replies against it, so any drift between a reply model and what a tool actually sends turns a previously-fine success into a validation failure.

## From the whole plan (Pass 2)

### 1. What the change does and why

The plan introduces one Pydantic reply model per tool reply shape in a new `models.py`, and each `@mcp.tool()` declares an `output_schema=` derived from its model, so all six tools advertise an `outputSchema`; it pins `mcp-service-kit` v0.4.0 and caps FastMCP to the kit's audited range. Success replies must stay key-for-key identical (serialized from the same model instance with `exclude_unset`), so the wire does not change, and branchable failures gain a structured error envelope with a stable code inside the existing `isError: true` result. It also adds contract tests across both discovery modes, both transports and both engine fakes, an LLM-free standalone example client, and a `docs/tool-contracts.md` page. The driver is that a downstream consumer (`mx-knowledge`) must currently hardcode each reply's shape because no tool advertises a schema, and the kit release that enables server-side output validation (v0.4.0) has now shipped, unblocking this.

### 2. How the existing system works, per this plan

Today all six "service tools" return FastMCP's `ToolResult` (text content blocks, `structuredContent`, and `isError`); because handlers are annotated `-> ToolResult`, FastMCP derives no `outputSchema`, so `tools/list` carries no schema and the kit validates nothing — a client must hardcode each reply's shape from prose. There are two discovery modes (eager `tools/list` showing the whole catalog vs. dynamic, with the catalog hidden behind the reserved `search_tools` / `call_tool` / `get_instructions`), two transports (stdio and HTTP), and two engines (Paddle and Docling, with engine fakes standing in for CI). Three tools build their reply dicts inline in `tool.py` and a `results.py` helper serializes them; the service layer is kept MCP-free (ADR-0004). Long replies that exceed `max_inline_chars` are paginated (`inline: false` / `next_first_page`), and Docling `format=json` results point at a separately served `document-v1.json` schema (ADR-0007).

### 3. Summary vs plan

- **Nit** — Summary, error envelope: the Summary abbreviates the envelope to `{"error": {"code": …}}`, while Terms, R5 and D4 define it as `{code, message, details?}`. The abbreviation reads as if only a code is present; state the fuller shape or say "code (plus message/details)".
- **Nit** — Summary, motivation: the Summary omits the motivating consumer (`mx-knowledge`) and the new `docs/tool-contracts.md` page, both load-bearing in Why / What-changes. Not strictly needed in a summary, but the consumer is the whole reason, so a one-clause pointer helps.
- No outright contradiction found between the Summary and the body: "additive-BREAKING / strict clients validate," "key-for-key identical," "caps FastMCP to the kit's audited window," "reply model as the single canonical producer," and the validator-applies-to-successes-only diagram all line up with What-changes, R6, D1–D3.

### 4. Sections I couldn't paraphrase (Blockers)

No findings. Every section paraphrases at a high level. Closest miss is **D3**: its prose-derivation sentence ("builders derive the summary from the data fields, then set `message` on the same instance") can be reworded but not fully understood, because "summary" and "message" are never defined — captured under items 5 and 7 rather than as a separate unparaphrasable section.

### 5. Project-specific terms used but never explained

- **Major** — `message` / "the `message` mirror" (R6, D3): R6 lists "the `message` mirror" among things that must not change, and D3 says builders "set `message`", but nowhere is the `message` field or the "mirror" defined — a reader cannot tell what field it is or what it mirrors.
- **Major** — "the summary" (D3): "builders derive the summary from the data fields" — "summary" is used as a defined concept but never defined, and it appears to be a third name for the prose/text content (cf. "prose" in D2/Summary). One term should carry it, with a definition.
- **Major** — "the stripped env" (R10; cf. "never the environment" in D5): used to mean an environment that must not set discovery mode, but never explained; a fresh reader cannot know what is "stripped" or from what.
- **Nit** — "the audit" / "the audit's field inventory" (Assumptions, notes.md#audit): referenced as the source of the model field inventory but not described in-plan; tie it to issue #18 explicitly here, not only by a notes link.
- **Nit** — "the harness" / "harness config" (R4, R10): used before D5 introduces the test harness (in-process `fastmcp.Client`, raw-JSON-RPC stdio session, HTTP process launcher); ordering makes first use opaque, though it is ultimately defined in-plan.

### 6. Places where the parts don't connect

- **Major** — R4 (2nd bullet) + Risks (bullet 2): the required reconciliation path ("takes the already-created job id from `error.details.structured_content`") and its risk mitigation both depend on the kit embedding the original reply at `error.details.structured_content` when a success fails validation. That mechanic is never stated in the plan and is not clearly covered by the linked decision (D4/notes.md#d4 describes the exception-to-envelope conversion, not the kit's failure-payload field). If this is kit CONTRACT.md behavior, link it from R4/Risks; a required client path should not rest on an unlinked, unstated field.
- **Nit** — What-changes, bullet 2: "one typed `results.py` helper stays the single place that serializes them (R6)" — R6 is the wire-stability requirement, not the "single serializer location" concept; the cross-reference points at the wrong requirement.
- **Nit** — R10 and Risks: refer to a "phase-01 pre-check" / "phase-02 gate," but the Phases table titles ("Adopt kit v0.4.0", "Typed replies and error codes") carry no phase numbers; the mapping is inferable from order but never stated.

### 7. Readability

- **Major** — R10 Given/When/Then (~45 words): "discovery forced eager through the harness's own config (never the stripped env) … (the guide's pre-check, here proving the untyped upgrade behavior-neutral)" — dense nested parentheses plus two undefined shorthands ("stripped env", "behavior-neutral"); had to reread to see it is the migration-guide pre-check run eager with no schemas yet.
- **Major** — D3, sentences 2–3: "…so key presence matches today exactly while the same class yields the schema. `get_ocr_result`'s read and write replies share one model whose branch-specific fields are all optional, descriptions naming the branch; builders derive the summary from the data fields, then set `message` on the same instance." — two long, parenthetical, jargon-dependent sentences; the undefined "summary"/"message" force a reread and still leave the prose-derivation mechanism fuzzy.
- **Nit** — Summary, sentence 2 (~42 words): the dash joins two ideas and "additive-BREAKING" only resolves in the trailing clause; splitting after "identical" would read cleaner.
- **Nit** — D2 "Rejected" sentence: two rejected options each with a multi-clause parenthetical ("prose and the raw-text block are lost and nulls always appear"; "a `ToolResult`-declared tool gets no schema at all"); needs a reread to separate the two rejections.
- **Nit** — Same fact twice: "additive-BREAKING because strict clients begin validating" appears in the Summary and again in the What-changes **BREAKING** note ("strict clients begin validating it") in different words; the Summary could point to it instead of restating.
