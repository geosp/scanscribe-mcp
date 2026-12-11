# Round-4 CONFIRMATION review — phase 03 — B1/M1/M2 fixes

Verdict: **0 Blocker, 0 Major — approved.** All three round-3 defects (B1, M1, M2) are
confirmed genuine fixes, not false greens. n1/n2/n3/n7 fixes are confirmed landed; n6/n8/n9
are addressed; n4/n5 stay accepted. Two residual Nits (neither a Blocker/Major): the demo is
still outside the repo's mypy scope, so round-3's "put the demo under mypy and fix the other
two errors" sub-item of B1 is not done; and an HTTP upload still POSTs to the server's
advertised absolute `upload_url` (no token rides, so M2's concern is resolved, but the upload
path is less hardened than the download).

Diff reviewed (frozen, tree clean): `61ccaed32dcb901f18e58a6671668b3c47060ed4..1ab17eb`,
fix commits `c4c8267` (check_client.py + tests) and `d428edd` (README + decision log).

## Checks I ran (read-only)

| Check | Result |
|---|---|
| `uv run ruff check .` | pass |
| `uv run ruff format --check .` | pass (177 files) |
| `uv run mypy` (repo, `packages=["scanscribe_mcp"]`) | pass, 26 source files |
| `uv run pytest tests/test_demo_contract_client.py -q` (dynamic) | 18 passed |
| `uv run pytest tests/test_demo_contract_client.py -q --tool-discovery eager` | 18 passed |
| Real stdio fake-launcher run, `--mode dynamic` (brief command) | exit 0, "all contract checks passed" |
| Real stdio `--mode eager` vs `--tool-discovery dynamic` server | exit 1, clear mismatch message |
| Real stdio `--mode eager` vs `--tool-discovery eager` server (README cmd) | exit 0, "mode: eager (forced)" |
| Non-vacuousness experiment (broken transport in a /tmp copy, repo untouched) | exit 1 with `TypeError: StdioTransport.__init__() got multiple values for argument 'keep_alive'` |
| `uv run mypy --strict docs/demos/.../check_client.py` | 3 errors (see Residual R1) |

## CONFIRM 1 — B1 (stdio CLI path + CI coverage): GENUINE

- **Transport rebuilt correctly.** `check_client.py:306-307` is now
  `parts = shlex.split(command)` then
  `Client(StdioTransport(parts[0], parts[1:], env=dict(os.environ), keep_alive=False))`. I
  verified the live constructor: `StdioTransport.__init__(self, command: str, args: list[str],
  env: dict[str,str] | None = None, cwd: str | None = None, keep_alive: bool | None = None,
  log_file = None)`, backed by pydantic `StdioServerParameters(*, command, args: list[str],
  env: dict | None, …)`. So positional binding now puts a `str` in `command`, a `list[str]` in
  `args`, a `dict` in `env`, and `keep_alive=False` as its own keyword. Correct.
- **The real CLI path runs green.** The brief's exact command against the fake launcher
  (`python -m tests.stdio_launcher --tool-discovery dynamic`) exits 0 and prints "all contract
  checks passed". The server's logs and the client's stdout share the terminal because the
  child's stderr is inherited; the MCP protocol runs over the child's stdout pipe and is not
  corrupted — the job drove and every reply validated.
- **CLI entry point is now CI-covered and NON-VACUOUS.** `test_the_cli_runs_a_whole_job_over_stdio`
  calls `cc.main([...])` (not the library functions). I proved the assertion is load-bearing:
  copying the file to /tmp and restoring the round-3 broken form
  `StdioTransport(*command.split(), keep_alive=False)` makes `_run` raise
  `TypeError: ... got multiple values for argument 'keep_alive'` at transport construction
  (the 5-token `split()` binds `keep_alive` positionally; no server is spawned). That `TypeError`
  is not in `_run`'s `except` list, so it escapes `main()` and the process exits non-zero — so the
  test's `rc == 0` assertion would **fail**, not pass vacuously. `main()`/`_run()` are genuinely
  exercised over both stdio and HTTP in both modes. B1 is fixed.

## CONFIRM 2 — M1 (discovery-mode mismatch + README commands + env): GENUINE

- **Real-mode detection and clean mismatch.** `_run` (`:311-320`) lists tools, sets
  `real_mode` from the presence of `search_tools`, and when `--mode` is forced and disagrees it
  prints a clear message and returns 1 *before* the drive. Observed:
  `contract check failed: --mode eager but the server runs dynamic; set the mode on the server
  (--command/--tool-discovery or --url), not the client`, exit 1. Pinned by
  `test_the_cli_reports_a_client_server_mode_mismatch` (rc==1).
- **README stdio block now sets the server mode.** Both stdio commands in
  `docs/demos/2026-12-11-typed-contract-client/README.md` carry `--tool-discovery eager` /
  `--tool-discovery dynamic` inside `--command`, with a note that the mode belongs to the server.
  The eager command form runs green end to end (exit 0, "mode: eager (forced)").
- **Env reaches the server.** The stdio child is built with `env=dict(os.environ)` (`:307`), so
  `SCANSCRIBE_MCP_*`, `CUDA_VISIBLE_DEVICES`, etc. now reach the server (this also closes round-3
  n6). The mode itself is passed as the `--tool-discovery` CLI arg, which the launcher parses.

## CONFIRM 3 — M2 (bearer riding on uploads/downloads): GENUINE

- **Plain client, no auth header.** `_make_http` (`:284-294`) returns
  `httpx.Client(base_url=<origin of the /mcp url>, timeout=120)` with **no** `Authorization`. The
  token is now used only in `BearerAuth` on the MCP transport (`:300-302`). Asserted by
  `test_the_http_upload_download_client_carries_no_bearer_token` (no `authorization` header;
  `base_url` == the origin).
- **Artifact fetched by path against the client's own origin.** `drive_job:274-275` takes
  `path = urlsplit(result["url"]).path` and does `http.get(path, …)` against the client-origin
  base, so the download never targets a host the server merely advertises in `base_url`. Pinned by
  `test_the_client_consumes_a_json_document_over_http` (both halves present: inline text + URL).
- **Docs match code.** `check_client.py` docstring (`:220-223`, "the /mcp bearer never rides
  along") and `_make_http` docstring, plus `docs/tool-contracts.md:192-193` ("the bearer token
  guards `/mcp`, never the link") and `:318` ("no bearer token needed — a download URL is itself
  the shared secret") all agree with the code. M2 is fixed.

## CONFIRM 4 — Nits

- **n1 (schema load-bearing in the JSON test): FIXED.** `_assert_schema_is_load_bearing` now
  covers all four tools including `create_upload_link` (`test_...:79-82`), and the JSON test calls
  it (`test_the_client_consumes_a_json_document_over_http`).
- **n2 (>=1 document validated): FIXED.** `drive_job` counts `validated` and raises
  `ContractError("a json job returned neither inline text nor an artifact URL")` when 0
  (`:266-280`).
- **n3 (raise instead of assert): FIXED.** No `assert` remains in `check_client.py` (grep: NONE);
  contract checks raise `ContractError`, and `_run`'s `except` list covers `ContractError`,
  `LookupError`, `jsonschema.ValidationError`, `httpx.HTTPError`, `OSError`. Nothing to strip
  under `-O`.
- **n7 (decision-log line for `UploadedFile` -> `ReplyModel`): FIXED.** New top row in
  `docs/decision-log.md` records the tightening, the reason, "Ships in" and "Rollback".
- **n6/n8/n9:** n6 (undocumented stdio env) — `env=dict(os.environ)` + README/docstring note. n8
  (`command.split()` → `shlex.split`) — done (`:306`). n9 (dead `removeprefix` branch) — the branch
  is gone; downloads use the path-against-origin form.
- **n4 / n5 stay accepted:** unchanged and still nit-level, consistent with the round-2 acceptance
  of the same patterns (round-2 accepted the launcher/`probe_server` duplication and the prose
  "When" column). The fix commits did not touch `tests/demo_probe.py`, `tests/reconcile_probe_launcher.py`,
  or the two near-identical stdio helpers (`stdio_subprocess` / `reconcile_stdio`), and
  `test_docs.py` still checks only the error-code set. These remain out-of-scope refactors, not
  regressions; no change requested.

## Residual (not Blocker, not Major)

- **R1 — demo still outside the repo mypy; round-3 B1 sub-item not completed.**
  `pyproject.toml` `[tool.mypy] packages = ["scanscribe_mcp"]` still excludes `docs/demos`, so the
  round-3 B1 guidance "Put the demo under mypy and fix the other two errors there" was **not**
  applied. `uv run mypy --strict` on the file still reports:
  - `:181 no-any-return` — `_recovered_job_id` returns `payload["job_id"]` (an `Any` from the
    dict) where `str | None` is declared;
  - `:265 union-attr` — `contents.text` on `TextResourceContents | BlobResourceContents`;
  - plus `:43 import-untyped` for `jsonschema` (missing stubs).
  This is typing hygiene only: it does not affect the runtime (the CLI is now exercised by CI,
  which was the substance of B1), and `mypy` in repo CI does not scan the demo by policy. I keep it
  as a Nit, not a reopen of B1. A clean follow-up: add a `[[tool.mypy.overrides]]` / extend the
  scope to the demo and annotate the two lines (e.g. `cast` / `isinstance` narrowing on `contents`).
- **R2 (informational) — uploads still target the server-advertised absolute URL.**
  `drive_job:231` POSTs to `link["upload_url"]`, an absolute URL, which httpx honors over the
  client's `base_url`; so uploads go to the host the server advertises while MCP and downloads use
  the client origin. **No token is sent** (plain client), so this is not a recurrence of M2, and
  the upload link's URL is itself the credential intended for the server's advertised base, so the
  behavior is consistent with AGENTS.md's upload-only-link model. Worth a one-line comment noting
  the deliberate asymmetry vs the download's path-only hardening; not a blocker.

## Notes / not re-audited

- Real engines and task 3.1 remain owner-only and were not run (per brief).
- The child's stray engine output (`fake engine stray output, page 1/2`) is the fake engine's test
  artifact and phase-02 territory; it did not corrupt the protocol in the run. Out of scope here.
- I did not use the prior-round reports beyond the supplied round-3 raw report for these conclusions.
