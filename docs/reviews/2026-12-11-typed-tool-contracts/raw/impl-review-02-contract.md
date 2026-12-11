# impl-review · phase 01 · round 2 · contract lens

- Reviewed revision: `a54c5b3` (HEAD); diff base `14529a1`.
- Coordinator note: reviewer sandbox denied `git`/`pytest`; static review. Verdict `passed` (2 acceptable Nits). Saved verbatim.

---

I have enough to render the review. I confirmed the working tree is at `a54c5b3`, mapped every round-1 Major (F1–F5) and accepted Nit (N10) against the round-2 revision, and checked each universal claim and server-building site statically (the sandbox denies `git`/`pytest`, so the "344 green each" outcome remains the coordinator's recorded run, as in round 1).

# Contract review — phase 01 (kit v0.4.0), round 2 · diff `14529a1..a54c5b3`

## 1. Promise inventory (promise → enforcing code → test that fails without it)

| Promise | Enforcing code | Exposing test |
| --- | --- | --- |
| **R10 scenario** — suite runs eager through the harness switch (not env); no result rejected | `conftest.py:19-27` (`--tool-discovery` option → `discovery.mode`); `discovery.py:25` mode attr; harnesses read `discovery.mode` | Whole-suite eager run (coordinator-recorded); honest-guard = `test_discovery_switch.py:78-116` ambient cases |
| **Task 1.1** pin kit v0.4.0 + `fastmcp>=4.2.4,<4.3` | `pyproject.toml:9-10`, `uv.lock` | `test_kit_adoption.py:16-19` (window); kit-0.4 validator presence proven by `test_validator_probe.py` (0.3 had no `OutputValidationMiddleware`) |
| **Task 2.1** `tool_discovery` params on in-process harnesses + `--tool-discovery` on both launchers; smoke each harness both modes | `service_helpers.py:98,103`; `http_helpers.py:38-52,76,80,184-186`; `stdio_launcher.py:29`; `http_launcher.py:33`; `test_stdio.py:26-27` | `test_discovery_switch.py:46-75` (explicit, both modes) |
| **Task 2.2** never force through env | `conftest.py:30-35` strips `MCP_*` via `discovery.ENV_PREFIXES`; no writer of `MCP_TOOL_DISCOVERY` | `test_discovery_switch.py:78-116` ambient cases assert the run's mode |
| **Task 2.3** no response cache, recorded | no cache import/`create_middleware`/`add_middleware` in `src/` | `test_kit_adoption.py:22-27`; note `notes.md:60-68` |
| **Task 3.1** validator active in both modes; record the details key | `validator_probe.py`; `validator_probe_launcher.py`; `test_validator_probe.py` | `test_validator_probe.py:56-64`; key `structured_content` recorded `notes.md:52` |
| **D1 rule** FastMCP capped to kit window | `pyproject.toml:9` | `test_kit_adoption.py:16-19` |
| **D5 rule** reuse existing harnesses, never env | harnesses extended; `instructions.py`, `discovery.py` helpers | tests reuse `detailed_text`/`tool_descriptions` |
| **R8/D5 token rule** (touched via `test_job_inputs`) | `server.py:49`; `test_job_inputs.py:44-53` | `test_http_instructions_describe_uploads` |

Every promise has both enforcing code and a failing test. No promise is unbacked.

## 2. Prior-round Majors — fix verification

- **F1 (ambient-eager unasserted)** — holds. `test_discovery_switch.py` adds one ambient no-mode case per harness, each asserting the catalog equals `discovery.mode`. If wiring broke, the ambient eager case fails rather than false-greens.
- **F2 (a server ignoring `discovery.mode`)** — holds. `test_upload_tools.py:86` now uses `stdio_client()`; inline builder gone; `discovery.py:4-5` narrowed to "build **and serve to a client**."
- **F3 (stale env-route note)** — holds. `notes.md:190` now reads `pytest --tool-discovery eager` and disclaims the env route; the stale 0.3.0 bullet rewritten.
- **F4 (unrecorded eager outcome)** — holds (recorded). `notes.md:194-198`. Count is the coordinator's recorded run (sandbox can't re-execute).
- **F5 (dropped token-rule assertion)** — holds. `test_job_inputs.py:44-48` re-asserts the token rule in the detailed text in both modes; `:49-53` keeps the dynamic bootstrap check; verified the detailed text contains the rule (`server.py:49`).

N1–N9 fixes present; N10 accepted items not reopened.

## 3. Universal-claim checks

- "never the environment": no writer of `MCP_TOOL_DISCOVERY`; env stripped at all four child-spawn sites + in-process. Honored.
- "every server ... serve to a client": every client-served site honors the mode; the two direct-build config-exit servers never serve a catalog. Honored.
- "each harness, eager and dynamic" + ambient guard: four harnesses have explicit + ambient. (Nit A for `make_client`.)
- "in both discovery modes" (3.1): probe parametrizes both. Honored.
- "before any tool gains a schema": no `output_schema=` added to the six tools. Honored.

## 4. Observability
Catalog flips observable at explicit + ambient scope for the four harnesses; validator rejection observable on both transports/modes; env-channel observable negatively. One gap: ambient-assert of `make_client` (Nit A) — behavior-invariant, cannot mask an R10 rejection.

## 5. Findings

Nit A — `test_tools.py:47-70` (`make_client`) honors `discovery.mode` but has no ambient catalog assertion (obs; R10/2.1). A future edit dropping the mode from `make_client` stays green (mode-invariant replies), so the regression is unasserted while `test_discovery_switch.py:1` opens "reaches every harness." Acceptable: untyped replies are identical across modes, so `make_client` cannot hide a schema rejection. Exposing test: none currently (the gap).

Nit B — `validator_probe_launcher.py:16-21` hand-parses `--tool-discovery` instead of reusing `discovery.parse_mode` (reuse; 2.1), and drops the lowercasing/validation the production launchers use. Acceptable: the probe test always passes valid lowercase literals. Also `discovery.py:41-46` reads `argv[i+1]` unguarded (IndexError not SystemExit on a missing value) — only reachable from suite-controlled callers.

No Blockers, no Majors.

VERDICT: passed
Reviewer status: contract lens complete; F1–F5 verified fixed, N1–N9 present, N10 respected; two acceptable Nits (make_client ambient-assert gap, probe-launcher duplicate flag parse); suite re-run not executable under sandbox.
