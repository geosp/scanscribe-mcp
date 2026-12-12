# impl-review · phase 01 · round 1 · scope lens

- Reviewed revision: `6fe4a3a` (HEAD); diff base `14529a1`.
- Coordinator note: reviewer sandbox denied `git`; it read the tree directly. Verdict `changes-requested` (2 Majors, 5 Nits). Report saved verbatim.

---

I have enough to judge the scope of the discovery switch. Here is the report.

---

# Scope review — Phase 01 · Adopt kit v0.4.0 (`git diff 14529a1..6fe4a3a`)

Lens: does the eager/dynamic discovery switch hold at the scope R10 / task 2.2 promises — i.e. the **whole suite under `pytest --tool-discovery eager`**, covering every server the suite starts — and do the individually-correct parts compose so each run's coverage is what the plan claims.

## Server-building inventory (mechanism coverage)

Sites that start a real MCP server, and whether they read the mode:

| Site | Honors `discovery.mode`? | Notes |
| --- | --- | --- |
| `service_helpers.stdio_client:103` | yes — `tool_discovery or discovery.mode` | in-process stdio harness |
| `http_helpers.http_config/http_server:52,81` | yes — `tool_discovery or discovery.mode` | in-process HTTP harness |
| `http_helpers.http_process:186-187` | yes — appends `--tool-discovery discovery.mode` if absent | HTTP subprocess |
| `test_stdio.StdioSession:27-28` | yes — appends `--tool-discovery discovery.mode` if absent | stdio subprocess |
| `stdio_launcher:28-29`, `http_launcher:32-33` | yes — parses `--tool-discovery` | subprocess entry points |
| `test_tools.make_client:59` | yes — `tool_discovery or discovery.mode` | 5th in-process builder, not smoke-tested |
| `test_docling:58-60,75-79,341-343`, `test_http_auth:43-48,54-58` | no — inline `AppConfig()` | but only call `.run()`/`validate_configuration` for **config-error paths**; never serve tools to a client → mode irrelevant (acceptable) |
| `validator_probe*` | by design — always both modes, ignores global | correct |
| `test_upload_tools.test_upload_tools_need_http:94-99` | **no** — inline `AppConfig()` → kit default dynamic | live in-process server + client that *calls tools* → see Nit 1 |

Composition checks: the dynamic-pinned test (`test_tools:100`), the smoke test's explicit per-case mode (`test_discovery_switch`), and the validator probe's both-modes parametrization each pass explicit modes that correctly win over the appended/`or` global (the helpers append only when the flag/param is absent). `conftest.clean_env` deletes `MCP_*` and the launchers ignore unknown flags, so the env is correctly not a channel (D5). These compose correctly. `ScanscribeMCPServer` does not override `create_mcp_app`, so the throwaway `ProbeServer(BaseMCPServer)` genuinely shares production's validator wiring — task 3.1's stand-in is valid.

## Findings

### MAJOR 1 — No test demonstrates that `--tool-discovery eager` actually runs the servers eager; a false-green "eager" run is undetectable
- **Location:** `tests/conftest.py:26-27` (sets global), `tests/discovery.py:21` (default `dynamic`), `tests/test_discovery_switch.py:37-76` (all 8 cases pass explicit modes), `tests/service_helpers.py:103`, `tests/http_helpers.py:52`, `tests/http_helpers.py:186-187`, `tests/test_stdio.py:27-28`.
- **Requirement / task:** R10 scenario ("runs in eager mode through the new harness switch → no result is rejected"); task 2.2 ("the whole suite … both green — the eager run proves the untyped upgrade behavior-neutral").
- **Failure scenario (state → wrong outcome):** The suite's only mode-differentiating assertions (`test_discovery_switch`) always pass `tool_discovery=`/`--tool-discovery` **explicitly**, never the ambient `discovery.mode`. Every other mode-aware test (`instructions.py`, `test_job_inputs`) branches *on* `discovery.mode` itself. So if the global plumbing regresses — `pytest_configure` is dropped or the option renamed, or a helper's `or discovery.mode` / a launcher's `if "--tool-discovery" not in args: args=…` is removed — then under `pytest --tool-discovery eager` every harness silently falls back to the kit default (`dynamic`), the adaptive tests take their dynamic branch and pass, the subprocess tests only call tools by name (works in both modes), and the whole suite is **green**. CI records an "eager pre-check" that never ran eager, defeating the exact false-green R10 exists to prevent.
- **Evidence:** `conftest.py:26-27`; `test_discovery_switch.py:40,47,54,74` (explicit only); `test_stdio.py:27-28` / `http_helpers.py:186-187` (append, unasserted in ambient); `test_tools.py:59`, `test_http_curl.py:52,81`, `test_http_logs.py:78`, `test_http_process.py:20` (call by name only).
- **Exposing test:** add a 5th parametrized case per harness that passes **no** mode and asserts the catalog equals `discovery.mode` — green in the default dynamic CI run, and it fails the instant the ambient→server wiring breaks; plus a negative check that a plain `pytest` vs `pytest --tool-discovery eager` produce opposite catalogs.

### MAJOR 2 — The delivered notes contradict the implemented R10 route and re-authorize the deleted env channel
- **Location:** `docs/plans/2026-12-11-typed-tool-contracts/notes.md:190` ("R10 gate: full suite under `MCP_TOOL_DISCOVERY=eager`"); stale companion `notes.md:85-87`.
- **Requirement / task:** R10 + task 2.2 ("**Never** force it through the environment …"); plan.md R10 line 146 already corrected to "the new test harness switch".
- **Failure scenario:** The phase-02/03 engineer follows notes.md:190 and runs `MCP_TOOL_DISCOVERY=eager pytest`. `conftest.clean_env` deletes every `MCP_*` in-process and the subprocess envs strip it, so the "eager" run is entirely `dynamic` and green — the same false green, now with the contract itself pointing the wrong way.
- **Exposing test:** the ambient case in Major 1 fails under the env route; the fix is editorial (rewrite the line to `pytest --tool-discovery eager`).

### NIT 1 — `test_upload_tools.test_upload_tools_need_http` starts a live server that ignores `discovery.mode` (judged acceptable)
- Location `test_upload_tools.py:94-99` builds inline `AppConfig()` → kit-default dynamic, ignoring the global. Accepted as a Nit because on a stdio server `create_upload_link`/`check_upload` always raise "needs the HTTP server" in *both* modes, so it never yields a typed success to validate in eager in any case, and the eager catalog/validator coverage of those tools is carried by the `http_server` tests which do honor the mode. Latent trap if it is later converted to assert the catalog or a success reply.

### NIT 2 — Smoke-test docstring overstates coverage
- `test_discovery_switch.py:1-8,6-7` claims the switch "reaches every harness" / "all four ways the suite builds a server"; it covers only the four helper harnesses, at explicit mode only, and never the ambient default.

### NIT 3 — `instructions.py` / `test_job_inputs` branch on the global, not the client's actual mode
- `instructions.py:19,29` and `test_job_inputs.py:42` key mode-specific reads off `discovery.mode`; correct only because those helpers are used with clients built at the same global — a client pinned to a different mode would mis-branch.

### NIT 4 — Launcher flag parsing bypasses the kit's lowercase validator
- `stdio_launcher.py:29`, `http_launcher.py:33` assign `sys.argv[i+1]` straight to `config.server.tool_discovery`; a mixed-case value would read as eager — unreachable via `conftest` `choices`, hence Nit.

### NIT 5 — R10 eager-run outcome is not recorded
- Task 2.2 is ticked `[x]` but, unlike 2.3 and 3.1, no line records a green eager run; with Major 1 the mechanism is not self-verifying, so the pre-check is unevidenced in the diff.

### NIT 6 — `notes.md:85-87` stale
- Still says "the environment still runs 0.3.0"; superseded by the pin.

## What holds at the promised scope
- The four named harnesses' catalogs genuinely invert with `--tool-discovery` when passed explicitly — R10's mechanism works for the scope task 2.1 literally names.
- The validator fires in both modes on both in-memory and stdio (`test_validator_probe.py`, 4 cells), matching task 3.1's promised scope.
- Env isolation is correct; pinned-mode vs global composition is correct.
- Pins match D1: `fastmcp>=4.2.4,<4.3` and `mcp-service-kit@v0.4.0`.

The gap is scope-of-proof, not mechanism-correctness: the switch reaches the four helpers it was scoped to, but nothing demonstrates that the *ambient* `--tool-discovery eager` flips any server, and a stale note reopens the false-green env route.

VERDICT: changes-requested
Reviewer status: Scope lens — two Majors plus five Nits; the switch mechanism is correct for the four explicitly-mode-tested harnesses but the R10 "whole-suite eager" promise is asserted only at a smaller scope than it claims.
