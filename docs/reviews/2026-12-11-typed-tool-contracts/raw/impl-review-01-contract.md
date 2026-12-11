# impl-review · phase 01 · round 1 · contract lens

- Reviewed revision: `6fe4a3a` (HEAD); diff base `14529a1` (`git diff 14529a1..6fe4a3a`).
- Coordinator note: the reviewer's sandbox denied `git`/`pytest`/`ruff`, so its review is a static read of the tree; the coordinator separately ran the full suite in both modes (338 passed each) and `ruff`/`mypy` clean. Report saved verbatim below (not coordinator-authored).

---

I could not execute `git`, `pytest`, or `ruff` in this sandbox (the harness denies them: `{"permission":"bash","pattern":"git *","action":"deny"}` and a blanket `*` deny for anything beyond a few read-only commands), so this review is a static read of the tree at `6fe4a3a` plus the installed kit at `.venv/.../mcp_service_kit-0.4.0`. Where a promise depends on a *run* having happened (R10's "both runs green"), that is itself reported below as an observability finding.

# Phase 01 review — contract lens (kit v0.4.0 adoption)

## 1. Promise inventory

| Promise | Enforced at | Test that fails without it |
| --- | --- | --- |
| Task 1.1 / D1: kit pinned `@v0.4.0`, `fastmcp>=4.2.4,<4.3`, lock refreshed | `pyproject.toml:9-10`; `uv.lock:1299` (`rev=v0.4.0#a90a076…`), `uv.lock:718-744` (fastmcp 4.2.4) | `tests/test_validator_probe.py:56` fails on kit 0.3.0 (no `OutputValidationMiddleware`, `mcp_service_kit/server.py:273-277` is new in 0.4) — the probe is the pin's only executable proof; the FastMCP **cap** has no test (N6) |
| Task 2.1: `tool_discovery` param on in-process harnesses | `service_helpers.py:98,103`; `http_helpers.py:40,52,77,81`; `test_tools.py:51,59` | `tests/test_discovery_switch.py:37-48` |
| Task 2.1: `--tool-discovery` parsed by both launchers | `stdio_launcher.py:28-29`; `http_launcher.py:32-33` | `tests/test_discovery_switch.py:51-76` |
| Task 2.1: injection from the suite mode into subprocess harnesses | `http_helpers.py:186-187`; `test_stdio.py:27-28`; `conftest.py:16-27`; `discovery.py:21` | **none** — every smoke case passes the mode explicitly (Major 2) |
| Task 2.2: mode never travels through `MCP_*` env | `conftest.py:30-35`; env filters `http_helpers.py:188`, `test_stdio.py:29`, `test_validator_probe.py:39`; launchers set the attribute (`stdio_launcher.py:29`, `http_launcher.py:33`), never an env var | no repo-wide negative test; grep confirms no writer of `MCP_TOOL_DISCOVERY` — but `notes.md:190` still *prescribes* it (Major 3) |
| Task 2.2 / R10: whole suite runs eager and dynamic, both green | `discovery.mode` default + option | **none, and the outcome is recorded nowhere** (Major 2, Major 3) |
| Task 2.3: no response cache, recorded | grep-verified: `grep -rn "cache\|middleware" src/` → empty; kit default `create_middleware()→[]` (`mcp_service_kit/server.py:164-174`) | record: `notes.md:60-68`; no regression test (N7) |
| Task 3.1: validator active on a kit-built server, both modes, both transports; `error.details` key recorded | `validator_probe.py:45-48` (typed tool, violating payload), `validator_probe_launcher.py`; recorded key `structured_content` at `notes.md:44-58`, matching `mcp_service_kit/validation.py:103-114` | `tests/test_validator_probe.py:56-65` (4 cases). Without the middleware `result.is_error` is False → fails. ✔ genuinely typed |
| D5 (as it applies here): contract-mode switching by harness config only | as above | Major 2/3 |

## 2. Universal claims audited

R10/D5/"every"/"never" places this diff touches:

1. `service_helpers.stdio_client` — honors mode ✔ (`:103`)
2. `http_helpers.http_config` / `http_server` — ✔ (`:52`, `:81`)
3. `http_helpers.http_process` — injects flag ✔ (`:186-187`), no env leak ✔ (`:188`)
4. `test_stdio.StdioSession` — injects flag ✔ (`:27-28`), no env leak ✔ (`:29`)
5. `test_tools.make()` — ✔ (`:59`)
6. `stdio_launcher.py` / `http_launcher.py` / `validator_probe_launcher.py` — config attribute, no env write ✔
7. **`test_upload_tools.py:93-104` — MISSED**: builds `AppConfig()` + `ScanscribeMCPServer` + `create_mcp_app()` with the kit default `dynamic`, ignoring `discovery.mode` (Major 1)
8. `test_docling.py:58-67`, `test_http_auth.py:43-58` — build servers that `SystemExit` in `validate_configuration()` before serving; mode unobservable (N10)
9. `never the environment` — no code writes `MCP_TOOL_DISCOVERY`; but `notes.md:190` instructs the env route (Major 3)
10. `discovery.py:4-5` "flips **every** server the tests build to `eager`" — false per #7.

## 3. Findings

**Major 1 — the eager run is not the whole suite (over-claimed).**
Location: `tests/test_upload_tools.py:93-104`. Requirement: R10, phase task 2.2; the diff's own `tests/discovery.py:4-5` ("flips every server the tests build"), task 2.1 harness list.
Failure scenario: `pytest --tool-discovery eager`. `test_upload_tools_need_http` constructs `AppConfig()` (line 94) → `BaseServerConfig` default `tool_discovery="dynamic"` (`mcp_service_kit/config.py:116-122`) → that server keeps the search interface while the run claims eager. Today nothing fails (direct `tools/call` reaches hidden tools), but once phase 02 gives the upload tools an `outputSchema`, eager's distinct wiring — `skip_tools=()` (`mcp_service_kit/server.py:271-276`) and the eager catalog — is never exercised for these tools; an eager-only validation or catalog regression passes both the phase-02 eager gate and CI.
Evidence: `test_upload_tools.py:94-99` vs `discovery.py:4-5`; the equivalent mode-honoring harness already exists and this file already imports from the helpers (`test_upload_tools.py:22`): `service_helpers.stdio_client` (`service_helpers.py:94-113`).
Test that exposes it: point the test at `stdio_client()` (or add `tool_discovery=discovery.mode`), plus Major 2's ambient case; in an eager run the upload-tools server then lists `create_upload_link`.

**Major 2 — the default-mode threading the R10 pre-check depends on is unobserved for both subprocess harnesses.**
Location: `http_helpers.py:186-187`, `test_stdio.py:27-28`; gap in `tests/test_discovery_switch.py:37-76`. Requirement: R10 scenario, task 2.1's "smoke check that the switch actually changes what a client sees".
Failure scenario: delete `if "--tool-discovery" not in args: args = …` from either helper. `test_discovery_switch.py:54,74` pass `("--tool-discovery", mode)` explicitly, so all 8 smoke cases still pass, and every other subprocess test (`test_stdio.py:133,147`, `test_http_process.py`, `test_http_logs.py`, `test_http_curl.py`, `test_watchdog.py`) only calls service tools by name — which works in both modes — so a claimed eager run covers only the two in-process harnesses. That is precisely the false green design-review F10/G6 retired.
Evidence: `test_discovery_switch.py:54,74` (explicit flags); no assertion anywhere builds `StdioSession()`/`http_process()` with no flag and inspects the catalog. The in-process defaults *are* observed indirectly (`test_docling.py:302-320`, `test_json.py:335-347` would `KeyError` in eager; `test_job_inputs.py:42-47`).
Setup that observes it: add a 5th parametrized case per harness that omits the mode and asserts the catalog matches `discovery.mode` — green in the dynamic CI run, fails in an eager run the moment the injection or the default breaks.

**Major 3 — R10's "outcome recorded" is missing, and `notes.md` still prescribes the forbidden env route.**
Location: `docs/plans/2026-12-11-typed-tool-contracts/notes.md:190` ("R10 gate: full suite under `MCP_TOOL_DISCOVERY=eager`"); stale companion at `notes.md:85-87` (N1). Requirement: R10 ("the kit's 0.4 migration steps are worked through with their outcome recorded"), task 2.2 ("Never force it through the environment").
Failure scenario: the phase-02/03 engineer (or the owner, re-running the pre-check) follows the notes: `MCP_TOOL_DISCOVERY=eager pytest`. `conftest.py:30-35` deletes every `MCP_*` in the pytest process before any `AppConfig` is built, and `http_helpers.py:188` / `test_stdio.py:29` strip `MCP_*` from the child env — the "eager" run is entirely dynamic and green: the exact false green the requirement exists to prevent. Also, unlike tasks 2.3 and 3.1 (which got record sections at `notes.md:60-68` and `:44-58`), no line records the eager/dynamic suite results task 2.2 ticked `[x]`.
Evidence: `notes.md:190` vs `plan.md:145-146`, `phases/01-adopt-kit-040.md:38-41`, `notes.md:175-177`; design-review round 2 M-A/G5 (`reviews.md:50`; raw report `design-review-02-codebase-fit.md:29-44`) flagged this exact line as fixed — it is still there.
Test that exposes it: Major 2's ambient case fails under the env route; the record fix is editorial (rewrite line 190 to `pytest --tool-discovery eager`, add the run outcome).

**Major 4 — mode handling duplicated instead of reused, and the HTTP token rule becomes unasserted in eager.**
Locations: `tests/test_job_inputs.py:40-56` vs `tests/instructions.py:17-24`. Requirement: D5 ("reuse the existing harnesses"), task 2.1's stated purpose of the helper; R8/D8's token rule (earlier plan, kept live here).
Failure scenario (reuse): the kit changes how detailed instructions are exposed (eager gains `get_instructions`, or `structured_content["result"]` renames); the helper is updated, the inline branch is not — the upload test fails in one mode or its instruction check silently stops checking anything.
Failure scenario (coverage): line 54's `"Never ask the user for the server's token"` is asserted only in the dynamic branch, and only on the **bootstrap** text (`server.py:105`). Edit `HTTP_STEPS` (`server.py:46-61`) to drop that sentence: the dynamic branch still passes (bootstrap is a different constant), and in an eager run — where the detailed text *is* the initialize text (`mcp_service_kit/server.py:242-243`) and carries the rule at `server.py:49` — no test asserts it. Eager HTTP clients lose the token rule with a green suite.
Fix: call `await instructions.detailed_text(s.mcp)` for the shared asserts in both branches and keep the dynamic-only bootstrap asserts; assert the token sentence on the detailed text.

## Nits (one line each)

- N1 `notes.md:85-87` still says "the environment still runs 0.3.0" and defers the validator re-check — contradicted by `uv.lock:1299`, `.venv/.../mcp_service_kit-0.4.0.dist-info` and the new probe section; couldn't verify (stale doc only).
- N2 `test_validator_probe.py:39` adds a third copy of the subprocess env-prefix filter (`http_helpers.py:188`, `test_stdio.py:29`; the tuple a fourth time at `conftest.py:34`) — a new prefix added in one copy leaks developer env into one harness.
- N3 `--tool-discovery` is hand-parsed in three launchers (`stdio_launcher.py:28-29`, `http_launcher.py:32-33`, `validator_probe_launcher.py:20-21`) with `sys.argv[i+1]` assigned straight onto the config, bypassing the kit's lowercase validator (`mcp_service_kit/config.py:135-138`), so `--tool-discovery Eager`/a typo silently means eager instead of failing.
- N4 `instructions.py:31` (name+description) vs `:36` (`str(hit)`, which also carries input-schema text) make the mode oracles non-comparable — a docling substring can pass via a property description in dynamic and fail in eager; return the hit's `description` field.
- N5 The raw stdio initialize handshake is now copied a third time (`test_discovery_switch.py:56-63`) beside `http_helpers.py:97-106` and `test_stdio.py:113-119`, and already drifted: hardcoded `"2025-06-18"` vs `mcp_types.LATEST_PROTOCOL_VERSION` — a protocol bump updates one copy and the smoke test goes stale; put `initialize()` on `StdioSession`.
- N6 Nothing tests the `fastmcp<4.3` cap (`pyproject.toml:9`); per `notes.md:78-79` FastMCP 4.3 breaks the kit's internal hooks, and a re-lock that lifts the cap surfaces only in the kit's CI.
- N7 Task 2.3's "no cache" record has no regression guard; one line (`assert ScanscribeMCPServer(config.server, service).create_middleware() == []`) would keep `notes.md:60-68` true.
- N8 `notes.md:56`'s claim that the validator message names the tool/JSON-path and never a server path is unasserted — `test_validator_probe.py:60-65` checks code and the details key only; kit-owned text, so low risk.
- N9 `test_docling.py:58-67` and `test_http_auth.py:43-58` build servers at kit-default discovery; harmless (they exit in `validate_configuration()` before serving), but they are "servers the tests build" per `discovery.py:4-5`'s wording.
- N10 `service_helpers.py:103`, `http_helpers.py:52`, `test_tools.py:59` each re-spell `tool_discovery or discovery.mode`; fine, just a third idiom to change if the sentinel type changes.

## 4. What checks out

- `--tool-discovery eager` is a real eager run for the four harnesses the phase named: the flag/config reaches the kit (`mcp_service_kit/server.py:220-243`) and `test_discovery_switch.py` proves catalog inversion for in-process stdio, in-process HTTP, stdio subprocess and HTTP subprocess.
- No mode leaks via environment anywhere in the diff: launchers assign the config attribute; every child env is filtered; `conftest.py` deletes `MCP_*`; `MCP_HOST/MCP_PORT` are the only `MCP_*` vars written, for the port, as before.
- The validator probe is honest: a non-reserved typed tool (`validator_probe.py:20-48`) whose violating success is replaced by `isError` + `output_validation_failed` and whose `error.details.structured_content` equals the original payload (`test_validator_probe.py:60-65`), matching `mcp_service_kit/validation.py:103-114`; on 0.3.0 the `is_error` assert fails. Dynamic reachability of a hidden tool by direct `tools/call` is confirmed in FastMCP (`transforms/search/base.py:301`).
- Task 2.3's grep record is accurate: `grep -rn "cache\|middleware" src/` returns nothing; the only middleware on a server is the kit's own, added last (`mcp_service_kit/server.py:273-277`).
- `test_paddle_guard.py:22` uses `runpytest_subprocess`, so the nested session cannot clobber `discovery.mode` in the parent.

VERDICT: changes-requested
Reviewer status: contract lens complete; blocked on `git`/`pytest` execution by sandbox denies — R10's "both runs green" is unverifiable here and is reported as Majors 2–3.
