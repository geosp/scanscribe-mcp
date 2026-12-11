# impl-review · phase 01 · round 2 · scope lens

- Reviewed revision: `a54c5b3`; diff base `14529a1`.
- Coordinator note: reviewer sandbox denied `git`/`pytest`; static review. Verdict `changes-requested` — one NEW Major (F1: ambient cases are tautological about the conftest→global provenance; a silent `pytest_configure` break would false-green an eager run) and one overclaiming docstring; all other round-1 scope items (Major 2, Nits 1,2,4,5,6) verified fixed; no phase-02/03 over-delivery. Saved verbatim.

---

Reviewed revision: `a54c5b3` (working tree read directly). Diff base `14529a1`. **Static only** — the sandbox denies `git` and `pytest`, so I could not execute the suite or `git diff`; I read every cited file in the checked-out tree (the brief states `a54c5b3` == HEAD `810d5b6` for code; the later commit adds only review markdown, which I ignored). All findings cite code I opened.

## Server-building inventory

Every site that starts/serves an MCP server to a client:

| # | Site (file:line) | Kind | Honors `discovery.mode`? | Matters for R10? |
|---|---|---|---|---|
| 1 | `tests/service_helpers.py:95` `stdio_client` | in-process stdio | Yes — `tool_discovery or discovery.mode` (`:103`) | Yes |
| 2 | `tests/http_helpers.py:71` `http_server` / `:35` `http_config` | in-process ASGI | Yes (`:51`, passed through `:80`) | Yes |
| 3 | `tests/http_helpers.py:179` `http_process` | subprocess (HTTP) | Yes — appends `--tool-discovery discovery.mode` when flag absent (`:185-186`) | Yes |
| 4 | `tests/test_stdio.py:22` `StdioSession` | subprocess (stdio) | Yes — appends `--tool-discovery discovery.mode` (`:26-27`) | Yes |
| 5 | `tests/test_tools.py:47` `make_client` | in-process | Yes (`:59`) | Yes |
| 6 | `tests/validator_probe.py:67` + `validator_probe_launcher.py` | throwaway probe (in-memory + stdio) | Explicit `mode` always passed by `test_validator_probe.py:41,50` | Probe for task 3.1, not a production server; runs both modes explicitly |

Servers built but that never serve `tools/list` to a client (discovery is moot; no false-green vector): `test_docling.py:60` (run→`SystemExit`), `:76-79`/`:341` (`check_engine_installed`), `test_http_auth.py:45` (run→exit), `:56` (`validate_configuration`), `test_kit_adoption.py:27` (`create_mcp_middleware` only). These build config only and are correctly mode-agnostic.

**No server-building site that serves tools to a client ignores `discovery.mode`.** The round-1 Nit 1 inline-`AppConfig()` site is gone (see below).

## Round-1 fix verification

- **Major 1 — fixed for the harness/launcher half, NOT for the conftest→global half.** Four AMBIENT no-flag cases now exist, one per helper harness: `test_ambient_in_process_stdio` (`test_discovery_switch.py:81`), `test_ambient_in_process_http` (`:89`), `test_ambient_stdio_subprocess` (`:97`), `test_ambient_http_subprocess` (`:110`); each asserts `check_catalog(..., eager=discovery.mode=="eager")`. A harness/launcher that ignores the global **would fail** an eager run (e.g. if `stdio_client` dropped `or discovery.mode`, the eager assertion sees a dynamic catalog and fails). But each ambient assertion's *expected* value is `discovery.mode`, which is also what the harness reads — the check is **tautological about the global's provenance**: a conftest→global break (`pytest_configure` at `conftest.py:26-27` removed, renamed, or made a no-op) leaves `discovery.mode` at its `dynamic` default, all four ambient cases still pass, and `pytest --tool-discovery eager` **false-greens** as dynamic. See Finding F1.
- **Major 2 — fixed.** `notes.md:191-193` now prescribes `pytest --tool-discovery eager` and explicitly warns "Not `MCP_TOOL_DISCOVERY=eager`: … the environment is not a channel (D5)". The only remaining `MCP_TOOL_DISCOVERY` string is that negative; no reference instructs a future engineer to use the env channel.
- **Nit 1 — fixed.** `tests/test_upload_tools.py:88-93` `test_upload_tools_need_http` now builds the server through `stdio_client()` (the mode-honoring harness); no inline `AppConfig()` server remains.
- **Nit 2 — fixed (docstring).** `test_discovery_switch.py:1-11` now states "every harness the suite builds a client against" and describes explicit + ambient "for each of the in-process and subprocess harnesses", matching the 4+4 cases. (Caveat: the docstring's `:9-10` claim about the conftest→global link overpromises — see F1.)
- **Nit 4 — fixed.** Both production launchers now lower-case/validate via the kit lowercaser: `tests/stdio_launcher.py:29` and `tests/http_launcher.py:33` call `discovery.parse_mode(sys.argv)` (`discovery.py:35-46`).
- **Nit 5 — fixed.** `notes.md:194-198` records both green runs: "`dynamic` (default) and `--tool-discovery eager`, 344 tests each, 2026-12-11".
- **Nit 6 — fixed.** `notes.md:85-88` now reads "the environment now runs kit 0.4.0" (no "still runs 0.3.0").

## Scope creep check (phase 02/03 leakage)

Confirmed **clean**:
- `grep src/` for `output_schema=`: no production `@mcp.tool()` carries it (`start_ocr_job/tool.py:34`, `get_ocr_job:19`, `cancel_ocr_job:27`, `get_ocr_result:46`, `create_upload_link:18`, `check_upload:20` — all plain decorators). No `outputSchema` derivation in `src/`.
- `ToolResult` hits in `src/` are all **pre-existing** (the `results.reply()` helper at `results.py:11,114,124` and the six `-> ToolResult` return annotations) — not new typed replies. `validator_probe.py`'s `ToolResult`/`output_schema` are a test-only throwaway (task 3.1), out of scope by design.
- No error-code envelope / coded exceptions in `src/` (`grep` for `unknown_job|needs_http|"code"|error_code|invalid_arguments|…` → only an unrelated HTML `<code>` tag in `upload_page.html:74`).
- `src/.../models.py` absent; `src/.../results.py` still in its original location (not relocated); `docs/tool-contracts.md` absent (phase 03 not started).

Phase 01 is a behavior-neutral kit upgrade + test-harness switch only. `pyproject.toml:9-10` pins `fastmcp>=4.2.4,<4.3` + kit `@v0.4.0`; `uv.lock:1297-1299` resolves kit `0.4.0` (rev v0.4.0) and `uv.lock:718-719` fastmcp `4.2.4` (inside the window) — task 1.1 consistent.

## Under/over-delivery vs R10

**No over-delivery** into phase 02/03. **Under-delivery:** R10's pre-check is *demonstrated* end-to-end (all client-serving harnesses honor `discovery.mode`; explicit-flip and ambient-harness-wiring cases exist), and the whole-suite scope is structurally reached — **but the guard does not enforce its own provenance link**: a silent conftest→global break makes an eager run a false-green, which is the precise failure R10's ambient cases exist to prevent, and which the new file docstring claims is impossible.

## Findings

**F1 — Major — `tests/test_discovery_switch.py:85,93,104,115` (assertion) + `:9-10` (docstring) + `tests/conftest.py:26-27`.**
The four ambient cases assert `eager=discovery.mode=="eager"`, but `discovery.mode` is the *same value* each harness reads as its default, so the check only proves "harness == global", not "global == `--tool-discovery`". The only code that copies the CLI option into `discovery.mode` is `conftest.py:26-27`; no test asserts that copy happens. A realistic silent break — renaming/removing `pytest_configure` or making it a no-op (lint-clean: F841/mypy don't flag an unused module function; `getoption` only errors when the key is absent) — leaves `discovery.mode="dynamic"`, passes all four ambient cases, and records a phantom "344 eager tests" (`notes.md:194-195`). Why it matters under scope: R10's whole value is that the eager pre-check is real, and phase 02's eager+schemas gate plus the recorded outcome rest on it; the `:9-10` docstring explicitly claims "if the conftest→global→harness/launcher wiring breaks, an ambient case here fails" — false for the conftest→global link. How to expose: `grep`/read shows no test pins `discovery.mode` to the configured option. **Fix (one line, in-process):** have an ambient case assert `discovery.mode == request.config.getoption("--tool-discovery")` (non-tautological), or add a pytester session asserting the same (the repo already loads pytester via `pyproject.toml:87` and has a precedent in `test_paddle_guard.py`). This closes Major 1's "would FAIL, not false-green" clause.

## Non-findings (verified, acceptable)

- **Nit 3** (`instructions.py:19,31`, `test_job_inputs.py:49` branch on `discovery.mode`): accepted from round 1 — those helpers run against clients built at the same global, so the branch matches the client's mode. Not reopened.
- Round-1 **N10** items: not reopened.
- `validator_probe_launcher.py:19-21` does *not* use `discovery.parse_mode` — acceptable: it is a throwaway probe (task 3.1), always launched with an explicit `--tool-discovery <mode>` from `test_validator_probe.py:41`, and is not one of the "production launchers" Nit 4 targeted. No new scope problem.
- Subprocess harnesses use `discovery.subprocess_env()` (`discovery.py:28-32`) to strip `MCP_*`/`SCANSCRIBE_MCP_*` from children, closing the env channel on both ends (`test_stdio.py:28`, `http_helpers.py:187`). Consistent with D5.
- The mode-agnostic config/run/startup-check server builds (`test_docling.py`, `test_http_auth.py:45,56`, `test_kit_adoption.py:27`) correctly omit `tool_discovery`; they never serve `tools/list`, so R10 is unaffected and they cannot false-green.

VERDICT: changes-requested

Reviewer status: fresh-context scope-lens reviewer, round 2, static only (git/pytest denied). One Major (F1: the conftest→global half of Major 1 is a tautological guard that can false-green an eager run, and the new docstring overclaims it); all other round-1 scope items (Major 2, Nits 1,2,4,5,6) verified fixed; no phase-02/03 over-delivery; no client-serving site ignores `discovery.mode`.
