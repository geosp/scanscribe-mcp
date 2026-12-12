# impl-review · phase 01 · round 3 · scope lens (confirm)

- Reviewed revision: `2ac1d2f`; diff base `14529a1`.
- Coordinator note: reviewer sandbox denied `git`/`pytest`; static review. Verdict `passed` — H1 (tautological ambient guard) confirmed closed by the new `test_ambient_mode_is_the_configured_option`; coverage not weakened; docstring corrected; no phase-02/03 leakage; no new findings. The coordinator separately mutation-confirmed the guard (neutralizing `pytest_configure` false-greens the old ambient catalog cases but FAILS the new assertion) and re-ran the full suite green in both modes (345 each). Saved verbatim.

---

Reviewed revision `2ac1d2f`, diff base `14529a1`. **Static review only** — the sandbox denies `git`/`pytest` execution here, so I could not run the suite; findings below are from reading files.

## H1 closure analysis

The added guard is `tests/test_discovery_switch.py:84-93`:

```python
def test_ambient_mode_is_the_configured_option(request: pytest.FixtureRequest) -> None:
    assert discovery.mode == request.config.getoption("--tool-discovery")
```

The two sides of the equality are populated by **independent mechanisms**:

- `request.config.getoption("--tool-discovery")` is served by pytest's own option machinery. `pytest_addoption` (`conftest.py:16-23`) registers the option with `choices=["dynamic","eager"], default="dynamic"`; pytest parses the command line into `config.option` at startup, with **no dependence on any hook body**. `getoption` just reads that store.
- `discovery.mode` starts at `"dynamic"` (`discovery.py:25`) and is written **only** by `conftest.pytest_configure` (`conftest.py:26-27`: `discovery.mode = config.getoption("--tool-discovery")`). Nothing else mutates the global (the harnesses only *read* it; `discovery.parse_mode` is for subprocess argv, not the global).

Therefore the equality is between (a) the option as pytest parsed it and (b) the global as only `pytest_configure` could have set it — it asserts the **copy happened**, not that a value equals itself.

- **Normal case** — default run: `getoption`→`"dynamic"`, `pytest_configure` sets `discovery.mode="dynamic"`; `"dynamic"=="dynamic"` → pass. Eager run: `getoption`→`"eager"`, configure sets `discovery.mode="eager"`; `"eager"=="eager"` → pass.
- **Broken-conftest-under-eager** (`pytest_configure` renamed/removed/no-op): pytest still parses `--tool-discovery eager` into `config.option` (the parser runs regardless of the hook), so `getoption`→`"eager"`; but the global is never reassigned and stays `"dynamic"`. The assertion `assert "dynamic" == "eager"` **fails**.

This is exactly what the four ambient catalog cases cannot do. Each builds its harness with **no explicit mode**, so the harness default reads `discovery.mode` (`service_helpers.py:103` `tool_discovery or discovery.mode`; `test_stdio.py:26-27` appends `discovery.mode`; `http_helpers.py:185-186` and `:51`), and the expected value is itself computed as `eager=discovery.mode == "eager"` (e.g. `test_discovery_switch.py:100`). Expected and observed both derive from the *same* global, so a dead `pytest_configure` leaves both at `dynamic` and the case still passes — a tautology. **An eager run can no longer false-green:** the provenance guard fails loudly at `test_discovery_switch.py:93`. H1's failure mode is closed.

## Coverage not weakened

The fix only *added* a case. Still present:

- Explicit-mode cases (global→harness flip, parametrized `[True, False]`): `test_in_process_stdio:47`, `test_in_process_http:54`, `test_stdio_subprocess:61`, `test_http_subprocess:73`.
- Ambient catalog cases (the four, harness vs `discovery.mode`): `test_ambient_in_process_stdio:96`, `test_ambient_in_process_http:104`, `test_ambient_stdio_subprocess:112`, `test_ambient_http_subprocess:125`.

The provenance guard `test_ambient_mode_is_the_configured_option:84` is inserted without touching any of these. Existing coverage intact.

## Docstring accuracy

The module docstring was rewritten to name **two independent links** rather than claim one assertion proves the whole path: `test_discovery_switch.py:9` "Two independent links, not one tautology"; `:10-11` "`test_ambient_mode_is_the_configured_option` pins conftest→global (…a silent `pytest_configure` break fails an eager run rather than false-greening it as dynamic)"; `:12-13` "each ambient catalog case pins that global to its harness". The test's own docstring (`:85-92`) likewise states `getoption` is filled independently of `pytest_configure`. The prior provenance overclaim (round-2 H1) is removed and the wording now matches what each assertion actually proves. (The remaining "every harness" phrasing touches the `make_client` gap = accepted round-2 nA; not reopened.)

## Scope-creep re-check

- `git diff --name-only 14529a1..2ac1d2f -- src/` → **empty**. No production `src/` file changed; behavior unchanged since round 2.
- Grep over `src/` for the round-3 markers:
  - `output_schema=` → **0 matches** in `src/`.
  - `models.py`, `docs/tool-contracts.md`, `results.py` relocation → **no new src paths** in the grep or the diff; `docs/tool-contracts.md` not created (diff adds only notes/plan/reviews/phases/01 + raw review files).
  - `ToolResult` appears in `results.py:11,114,124` and each feature `tool.py`, but these are **pre-existing baseline** returns, not introduced here (those files are absent from the diff). No `ToolResult`-typed *reply* or error-code envelope was added.
- Non-`src/` changes since round 2 are exactly: `tests/test_discovery_switch.py` (+131 new) plus docs (`notes.md`, `reviews.md`, `plan.md`, `phases/01`, raw reports) and the previously-reviewed test/launcher/lock files. No phase-02/03 leakage.

## Findings

none. The provenance guard is a genuine, non-vacuous equality (`tests/test_discovery_switch.py:93`) using a standard `request` fixture, cannot spuriously fail a legitimate run (both sides agree in default and eager), and cannot pass vacuously (it compares two independently-sourced values). No fixture-usage error, no unfailable test, no new scope issue.

## Non-findings (accepted, not reopened)

- Round-2 nA (`make_client` ambient-catalog gap), nB (`validator_probe_launcher` hand-parse), nC (`stdio_client` initialize-outside-`try`).
- Round-1 N10 items and round-1 Nit 3.

VERDICT: passed

Reviewer status: static review completed (could not execute `git`/`pytest`; suite green both modes is per notes.md `194-200`, which I did not independently run).
