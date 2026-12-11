# Reviews · Discoverable, typed MCP tool contracts

## 2026-12-11 · design-review · whole plan · round 1 · changes-requested

Reviewed revision: `ac1010c` (planning docs commit). Reviewers: fresh reader ✅ · codebase fit ✅ ·
zoom out ✅ (raw reports in `docs/reviews/2026-12-11-typed-tool-contracts/raw/`). Policy: profile
`small` raised to `full` by `risk: rigorous` + triggers `public-contract`, `migration`; all three
lenses ran.

| ID | Sev | Lens | Finding | Resolution |
| --- | --- | --- | --- | --- |
| F1 | Blocker | fresh reader | R2 scenario uses pagination vocabulary (`inline limit`, `next_first_page`, paged reply) never introduced in the plan | fixed: Terms · pagination (R2 vocab defined) |
| F2 | Blocker | fresh reader | "registered service tool" scope ambiguous against the kit's reserved discovery tools | fixed: Terms · service tool; R1 wording |
| F3 | Major | fresh reader | core terms used unexplained: kit, `structuredContent`, `ToolResult`, engine, fixture | fixed: Terms · kit/FastMCP, structuredContent, ToolResult, engine, fixture |
| F4 | Major | fresh reader | Summary's "key-for-key identical" omits the additive-BREAKING framing and the FastMCP cap | fixed: Summary adds additive-BREAKING clause and the FastMCP cap |
| F5 | Major | codebase fit + zoom out | `get_ocr_result`'s two success shapes vs one schema undecided; `reply()`/`message` build-order unspecified | fixed: D3 merged get_ocr_result model + message build order; notes.md#d3 |
| F6 | Major | codebase fit + zoom out | error codes impossible as stated: branchable failures are bare `ValueError`s, `tool_errors` collapses them, and raises can't carry structured content — taxonomy and raise→return point unspecified | fixed: D4 typed-exception taxonomy, tool layer returns error results; notes.md#d4; phase 02 task 3.1 |
| F7 | Major | zoom out | `engine_unavailable` unreachable as a tool error (engine failure is job-state text on a success) | fixed: engine_unavailable removed from D4; failure channel documented; notes.md#d4 |
| F8 | Major | zoom out | "results.py only producer" false today; three tools build structured dicts inline, relocation untasked | fixed: What changes reworded; phase 02 task 1.2 moves the inline dicts |
| F9 | Major | zoom out | duplicate-`start_ocr_job` mitigation contradicts R4's `isError`+code-only client; reconcile needs `error.details` | fixed: R4 scenario + example reconciles from error.details; phase 03 task 1.1 |
| F10 | Major | codebase fit + zoom out | eager pre-check mis-specified: `conftest.py` strips `MCP_*` env (false green), and at phase 01 the validator is a pass-through (no schemas yet) — real guard must be the phase-02 both-modes suite | fixed: R10/phase 01 task 2.1 inject discovery via config; Risk 3 gate moved to phase-02 both-modes suite |
| F11 | Major | codebase fit | audit omits `images` input kind; the "matches production behavior" assumption false as written | fixed: notes.md#audit adds images kind; phase 02 task 2.1 pins the enum |
| F12 | Nit | codebase fit | audit: `page_images` also set for image/zip uploads | fixed: notes.md#audit page_images condition |
| F13 | Nit | codebase fit | audit: `get_ocr_result` also raises `ToolError` directly | fixed: notes.md#audit error paragraph names get_ocr_result |
| F14 | Nit | codebase fit | `engine` must stay optional in the model (Paddle replies omit it) | fixed: D3 engine stays optional |
| F15 | Nit | codebase fit | kit-validator claim checked against the tag until phase 01 installs 0.4.0 | fixed: notes.md#d1 re-check claim in phase 01 task 3.1 |
| F16 | Nit | codebase fit | "docs generated from models" needs a `test_docs.py` extension, untasked | fixed: D6 + phase 03 task 2.1 test_docs.py generation check |
| F17 | Nit | zoom out | rollback must also revert/annotate the decision-log entries of task 03/2.2 | fixed: Rollout annotates decision-log entries on rollback; phase 03 task 2.2 |
| F18 | Nit | zoom out | document the error-result `structuredContent` interop caveat in Migration | fixed: notes.md#d6 interop caveat in Migration section |
| F19 | Nit | zoom out | `get_ocr_job` compares `state` as a string; models use the enum — align | fixed: phase 02 task 1.2 enum alignment |
| F20 | Nit | fresh reader | Summary diagram's validator edge reads as gating the error path too | fixed: Summary diagram error path bypasses the validator |
| F21 | Nit | fresh reader | "verified / published today" stated 2-3 times across Summary, Why, Links | fixed: duplicate verified/published wording removed |
| F22 | — | fresh reader | R8 and R4 hold several rules each | contested: each is a single rule ("behave exactly as today" / "must be able to"); the enumerations name its scope, not extra rules (writing.md rule 3) |
| F23 | — | fresh reader | R2 and R5 have two scenarios each | accepted: writing.md rule 3 allows one bullet per scenario under one rule |
| F24 | — | fresh reader | D1-D6 and the audit defer to `notes.md` | accepted: writing.md two-layers rule — evidence and depth live in notes.md, plan.md links; reviewers were lens-scoped (fresh reader sees plan.md only by design) |
