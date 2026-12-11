The phase-03 example client does not yet deliver R4 as documented: its stdio command-line path crashes before any server starts, and CI stays green because no test runs the command-line entry point. I count **1 Blocker, 2 Major and 9 Nits → changes requested.**

The rest is solid. The job drive, the reconciliation with no retry, and R7's inline and artifact validation all work through the tested functions on fakes, in both modes and on every transport tested.

## Checks I ran

| Check | Result |
|---|---|
| `uv run ruff check .` and `ruff format --check .` | pass |
| `uv run mypy` | pass, but only on `scanscribe_mcp` (see B1) |
| `pytest tests/test_demo_contract_client.py tests/test_docs.py -q` | 48 passed |
| `pytest -q` (dynamic) | 421 passed |
| `pytest --tool-discovery eager -q` | 421 passed |
| `check_client.main()` over HTTP, run by me against the fake-engine launchers | Paddle (server eager): pass, exit 0. Docling `format=json` (server dynamic): pass, inline and artifact both valid. `--mode eager` against a dynamic server: exit 1 (M1) |
| `check_client.main()` over stdio, against the fake launcher | crashes on connect (B1) |
| `mypy --strict` on `check_client.py` | 4 errors, one of which is B1 |

## Blocker

**B1. The stdio command line is broken, and "the same code paths run in CI" is false.**
- **Evidence:** `check_client.py:288-290` does `parts = command.split()` then `Client(StdioTransport(*parts, keep_alive=False))`. The constructor is `(command: str, args: list[str], env: dict | None, …)`, so `"uv run scanscribe-mcp"` becomes `args='run'` and `env='scanscribe-mcp'`. I checked this by building the transport on its own.
- **Run result:** against `python -m tests.stdio_launcher`, the client fails at connect with `RuntimeError: Client failed to connect: 2 validation errors for StdioServerParameters` ("args: Input should be a valid list", "env: Input should be a valid dictionary"). No server is spawned.
- **Mypy agrees:** `mypy --strict` on the file reports `check_client.py:290: "StdioTransport" gets multiple values for keyword argument "keep_alive"`.
- **Why CI is green:** `tests/test_demo_contract_client.py` only calls `cc.Contract`, `cc.drive_job`, `cc.start_job` and `cc._make_http` with clients the tests build themselves. `main()` and `_run()` never run, and `pyproject.toml:77` limits mypy to `packages = ["scanscribe_mcp"]`.
- **False claims as a result:**
  - Task 1.1 is ticked with "runs against a live URL or stdio command, `--mode`/`--transport` flags".
  - The demo README at line 45 says "The same code paths run in CI".
- **Failure scenario:** the owner runs task 3.1's Paddle stdio commands (demo README lines 24-29). Both crash immediately, including the default `--command`.
- **Fix:**
  - Build the transport as `StdioTransport(parts[0], parts[1:], env=…, keep_alive=False)`, with `parts = shlex.split(command)`.
  - Add tests that call `cc.main([...])` for stdio, using `--command "{sys.executable} -m tests.stdio_launcher --tool-discovery {mode}"`, and for HTTP, using `http_process` (my scratch script shows the HTTP one works).
  - Put the demo under mypy and fix the other two errors there: `:176` returns `Any`, and `:257` reads `.text` on a `TextResourceContents | BlobResourceContents` union.

## Major

**M1. The demo README's "both discovery modes" stdio command cannot pass in eager mode.**
- **Evidence:** demo README lines 24-29 run the same server command, `"uv run scanscribe-mcp"`, which defaults to dynamic (kit `server.py`: "default: MCP_TOOL_DISCOVERY, else dynamic"). Only the client's `--mode` changes.
- **Why it fails:** `--mode eager` only sets `contract.dynamic=False` (`check_client.py:294-296`). `output_schema` then looks in `tools/list`, which hides the service tools in dynamic mode (`:90-93`), and raises `LookupError`.
- **Reproduced:** over HTTP, `--mode eager` against a dynamic server gives "contract check failed: tools/list has no tool named 'create_upload_link'", exit 1.
- **Exporting the variable doesn't help:** with `env=None`, the MCP stdio client passes the child only `HOME`, `LOGNAME`, `PATH`, `SHELL`, `TERM` and `USER` (`mcp.client.stdio.get_default_environment`). So `MCP_TOOL_DISCOVERY=eager`, set before running the client, never reaches the server.
- **Failure scenario:** once B1 is fixed, task 3.1's eager stdio run still fails on a correct server.
- **Fix:** put the mode in the server command (`--command "uv run scanscribe-mcp --tool-discovery eager"`). Better still, when `--mode` is forced, detect the server's real mode as well and fail with a clear mismatch message.

**M2. The client sends the `/mcp` bearer token to URLs the server returns.**
- **Evidence:** `_make_http` (`check_client.py:268-276`) puts `Authorization: Bearer <token>` on the httpx client's default headers. That client then posts to `link["upload_url"]` (`:226`) and gets `result["url"]` (`:261-262`). Both are absolute URLs built from the server's `base_url` (`config.py:160-162`: `public_base_url`, else `http://localhost:{port}`).
- **This is not hypothetical:** in the demo tests the client's base is `http://127.0.0.1:PORT` (`http_helpers.py`) while the server's `base_url` is `http://localhost:PORT`. So `removeprefix(base)` never strips anything, and the token goes to the host the server named, on every CI run.
- **It contradicts the client's own docstring** (`:216-217`, "the bearer token guards only /mcp, never the upload link") and `tool-contracts.md:192-193` and `:318`.
- **Constraint:** AGENTS.md says to treat tool output as untrusted and uses the upload-only-link model.
- **Failure scenario:** a deployment with `SCANSCRIBE_MCP_PUBLIC_BASE_URL` pointing at a proxy, CDN or another host gets the server's `/mcp` token sent there on every upload and download. Anyone who copies the example inherits that pattern.
- **Mitigation already in place:** the in-process harness's `s.http` sends no `AUTH`, so the "no bearer needed" behavior is pinned elsewhere.
- **Fix:** use a plain httpx client with no auth header for uploads and downloads. Keep the token only in `BearerAuth` on the MCP transport.

## Nits

- **n1. Missing load-bearing check in the JSON test.** `test_the_client_consumes_a_json_document_over_http` (`test_demo_contract_client.py:136-156`) never calls `_assert_schema_is_load_bearing`. `Contract.call` skips validation when the schema is `None` (`check_client.py:135`), so the Docling server's reply validation could pass vacuously there. Separately, the helper (`:79-82`) leaves out `create_upload_link`, the first call in both HTTP tests. The risk is low because phase-02's `test_contract.py` covers the schemas, but adding both is cheap.
- **n2. Vacuous pass on Docling JSON.** If a JSON reply has `text: null` and no `url` (stdio, over the inline limit), `drive_job` (`:258-264`) validates no document and still prints "all contract checks passed". Fix: require at least one document to be validated, or page through `next_first_page`.
- **n3. Contract checks use `assert`.** `:222` and `:255` disappear under `python -O`, and an `AssertionError` isn't in `_run`'s `except` list, so the user gets a traceback. Raise `ContractError` instead.
- **n4. Duplicated test support (reuse).**
  - `demo_probe.ReconcileServer`/`reconcile_server` copy `validator_probe.ProbeServer`/`probe_server`, differing only in the service.
  - `reconcile_probe_launcher.py` copies `validator_probe_launcher.py` and parses `--tool-discovery` by hand instead of using `discovery.parse_mode`.
  - In the test file, `stdio_subprocess` and `reconcile_stdio` (`:51-76`) differ only by module name.
  - Fix: make `probe_server` take the service, and use one stdio helper with a `module=` argument, as `http_process` now has.
- **n5. Some doc content is still hand-typed.** Task 2.1 says "nothing hand-typed", but the "When" column of the error-code table (`tool-contracts.md:253-268`) is: `test_docs.py` checks only the code set. The page's JSON examples aren't validated either. I checked them against the models and all three pass today. Fix: generate "When" from an attribute on each `ToolProblem` subclass, and validate the examples in `test_docs.py`.
- **n6. stdio environment is undocumented.** `--command` children get only the six variables above, so `SCANSCRIBE_MCP_*`, `CUDA_VISIBLE_DEVICES` and similar never reach the server. Either document this or pass `env=dict(os.environ)`.
- **n7. Out-of-task schema change.** `models.py`: `UploadedFile` now subclasses `ReplyModel`, which tightens `check_upload`'s advertised `outputSchema` (the items gain `additionalProperties: false`). That's a public-contract change outside phase 03's tasks. It's safe: the producer builds exactly those three keys (`check_upload/tool.py:63`) and `test_contract.py` covers `check_upload`. It is recorded only in reviews.md as round-1 nit n7; give it a decision-log or plan-log line.
- **n8. `command.split()` breaks quoted arguments.** Use `shlex.split`; this can go in with the B1 fix.
- **n9. The demo's `removeprefix` branch is dead code under the test setup.** It never matches (see M2), so the relative-path branch has no coverage. It goes away with the M2 fix.

## No issues found

- **Reconciliation with no blind retry (R4 scenario 2):**
  - The code is correct: `start_job` (`check_client.py:139-169`) takes `error.details.structured_content.job_id`, raises otherwise, and has no retry loop. Nothing else in the client retries either.
  - The in-process test pins `submissions() == 1` (`test_demo_contract_client.py:160-167`).
  - The stdio test pins the first submission's id, and the probe makes each submission's id unique (`demo_probe.py:236-237`).
  - Neither test passes vacuously: without the kit middleware, the success path's `jsonschema.validate` would reject the stray key, and the test fails.
- **R7:** the served schema is fetched with `read_resource` and validated as Draft 2020-12, and inline and artifact are both validated. The test pins both halves as present (`:153-155`), in both modes.
- **Coverage matrix:**

  | Path | eager | dynamic |
  |---|---|---|
  | Paddle, in-process | ✓ | ✓ |
  | Paddle, stdio subprocess | ✓ | ✓ |
  | Paddle, HTTP subprocess | ✓ | ✓ |
  | Docling `format=json`, HTTP (inline + artifact) | ✓ | ✓ |
  | Reconcile, in-process and stdio | ✓ | ✓ |

  Docling over stdio isn't in this file. R7's stdio inline path relies on the phase-02 tests (`test_json.py`), which I didn't re-audit.
- **Failure and idempotency:** the client keeps no state. A crash after `start_ocr_job`, or a reply lost in transport, exits 1 without retrying, and a rerun starts a new job. That's acceptable because R4 limits reconciliation to `output_validation_failed`. Overlapping runs each get their own upload link and job. `open_links_exceeded` and `queue_full` come back as codes.
- **AGENTS.md hard constraints:** no breach in the server or test code.
  - No server code writes to stdout, and the new launcher logs to stderr.
  - Tests use only `FakeEngineFactory` and `FakeDocumentEngineFactory`.
  - No client paths are sent over HTTP.
  - `make_pages.py` draws self-made text, and there is no book material anywhere.
  - The client's own stdout prints are fine: they come from the client process.
  - The client's token handling (M2) is the one hygiene issue.

## Could not verify

- **The real engines and task 3.1 (owner-only).** The brief excluded them.
- **The README's exact stdio commands with `uv run scanscribe-mcp`.** The permission classifier blocked that run because it starts the real server. I showed the same defect with the fake stdio launcher and by building the transport directly. The failure happens before any process is spawned, so the server command doesn't change the result.
- **A real deployment with `public_base_url` set.** M2's off-host leak is inferred from the code and from the test setup (localhost vs 127.0.0.1), not observed on such a deployment.
- **The prior round reports.** I didn't use them for these conclusions.
