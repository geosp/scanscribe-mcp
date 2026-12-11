"""The typed-contract example client drives a real job and reconciles a validation failure (R4).

The client lives in `docs/demos/2026-12-11-typed-contract-client/check_client.py`. The whole-job
checks run it against the real fake-engine server through the in-process client, a real stdio
subprocess and a real HTTP subprocess (paddle and a Docling `format=json` job that fetches and
validates the stored artifact), in both discovery modes — covering R4 scenario 1 "either transport"
and R7's inline + artifact consumption on fakes (R9: no GPU). The reconciliation check runs the
client's start path against the throwaway `tests.demo_probe` server, whose ``start_ocr_job`` reply
breaks its own schema, and proves the client recovers the job id from the failure's
``error.details.structured_content`` and submits exactly once — no blind retry (R4 scenario 2). The
command-line entry point (`main`/`_run`) is also driven end to end on both transports, and a
client/server mode mismatch is checked, so the shipped CLI path is covered, not just the functions.
"""

from __future__ import annotations

import importlib.util
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import pytest
from fastmcp import Client
from fastmcp.client.auth import BearerAuth
from fastmcp.client.transports import StdioTransport

from . import discovery
from .demo_probe import first_job_id, reconcile_server, reset_submissions, submissions
from .fakes import make_pages
from .http_helpers import TOKEN, http_process
from .service_helpers import stdio_client

MODES = ["eager", "dynamic"]
ROOT = Path(__file__).resolve().parent.parent
CLIENT_PATH = ROOT / "docs" / "demos" / "2026-12-11-typed-contract-client" / "check_client.py"


def _load_client() -> Any:
    """Import check_client.py by path (docs/demos is not a package)."""
    spec = importlib.util.spec_from_file_location("typed_contract_client", CLIENT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


cc = _load_client()


@asynccontextmanager
async def stdio_subprocess(mode: str) -> AsyncIterator[Client[Any]]:
    """A client of the real server in a stdio subprocess (tests.stdio_launcher, fake engine)."""
    transport = StdioTransport(
        sys.executable,
        ["-m", "tests.stdio_launcher", "--tool-discovery", mode],
        env=discovery.subprocess_env(),
        cwd=str(ROOT),
        keep_alive=False,
    )
    async with Client(transport) as client:
        yield client


@asynccontextmanager
async def reconcile_stdio(mode: str) -> AsyncIterator[Client[Any]]:
    """A client of the reconcile probe in a stdio subprocess."""
    transport = StdioTransport(
        sys.executable,
        ["-m", "tests.reconcile_probe_launcher", "--tool-discovery", mode],
        env=discovery.subprocess_env(),
        cwd=str(ROOT),
        keep_alive=False,
    )
    async with Client(transport) as client:
        yield client


async def _assert_schema_is_load_bearing(contract: Any) -> None:
    """The advertised schema is fetched, non-null, and validation would run against it (Nit n4)."""
    for tool in ("create_upload_link", "start_ocr_job", "get_ocr_job", "get_ocr_result"):
        assert await contract.output_schema(tool) is not None, f"no advertised schema for {tool}"


@pytest.mark.parametrize("mode", MODES)
async def test_the_client_drives_a_whole_job_in_process(mode: str, tmp_path: Path) -> None:
    """Every non-error reply of a whole job validates against the advertised schema."""
    pages = make_pages(tmp_path / "pages", 3)
    async with stdio_client(tool_discovery=mode) as client:
        contract = cc.Contract(client)
        await _assert_schema_is_load_bearing(contract)
        result = await cc.drive_job(contract, pages=pages, fmt="text", engine="paddle")
        assert result["pages"] >= 1
        assert result["message"]
        # Branchable failures surface from isError and the code, never by parsing text.
        with pytest.raises(cc.ContractError) as raised:
            await contract.call("get_ocr_job", {"job_id": "f" * 32})
        assert raised.value.code == "unknown_job"


@pytest.mark.parametrize("mode", MODES)
async def test_the_client_drives_a_whole_job_over_stdio(mode: str, tmp_path: Path) -> None:
    """The same whole-job drive completes against a real stdio subprocess of the server."""
    pages = make_pages(tmp_path / "pages", 2)
    async with stdio_subprocess(mode) as client:
        contract = cc.Contract(client)
        await _assert_schema_is_load_bearing(contract)
        result = await cc.drive_job(contract, pages=pages, fmt="text", engine="paddle")
        assert result["pages"] >= 1
        assert result["job_id"]
        with pytest.raises(cc.ContractError) as raised:
            await contract.call("get_ocr_job", {"job_id": "f" * 32})
        assert raised.value.code == "unknown_job"


@pytest.mark.parametrize("mode", MODES)
async def test_the_client_drives_a_whole_job_over_http(mode: str, tmp_path: Path) -> None:
    """R4 "either transport": the HTTP upload-link flow and result drive complete over a server."""
    pages = make_pages(tmp_path / "pages", 2)
    with http_process(tmp_path, "--tool-discovery", mode) as (_process, base):
        http = cc._make_http(f"{base}/mcp")
        async with Client(f"{base}/mcp", auth=BearerAuth(TOKEN)) as client:
            contract = cc.Contract(client)
            await _assert_schema_is_load_bearing(contract)
            result = await cc.drive_job(
                contract, pages=pages, fmt="text", engine="paddle", http=http
            )
            assert result["pages"] >= 1
            assert result.get("url"), "an HTTP text result carries a stored download URL"
            with pytest.raises(cc.ContractError) as raised:
                await contract.call("get_ocr_job", {"job_id": "f" * 32})
            assert raised.value.code == "unknown_job"
        http.close()


@pytest.mark.parametrize("mode", MODES)
async def test_the_client_consumes_a_json_document_over_http(mode: str, tmp_path: Path) -> None:
    """R7: a Docling `format=json` job's inline text and stored artifact both validate."""
    pages = make_pages(tmp_path / "pages", 3)
    with http_process(tmp_path, "--tool-discovery", mode, module="tests.http_docling_launcher") as (
        _process,
        base,
    ):
        http = cc._make_http(f"{base}/mcp")
        async with Client(f"{base}/mcp", auth=BearerAuth(TOKEN)) as client:
            contract = cc.Contract(client)
            await _assert_schema_is_load_bearing(contract)
            result = await cc.drive_job(
                contract, pages=pages, fmt="json", engine="docling", http=http
            )
        # drive_job asserted schema==SCHEMA_URI, validated the inline document, and validated the
        # downloaded artifact against the served document-v1.json (else it raised). Pin both halves
        # present so a regression that clears either can't silently skip its validation branch.
        assert result["schema"] == cc.SCHEMA_URI
        assert result.get("text") is not None, "an inline json document is present"
        assert result.get("url"), "a json document over HTTP stores a downloadable artifact"
        http.close()


@pytest.mark.parametrize("mode", MODES)
async def test_the_client_reconciles_a_validation_failure_in_process(mode: str) -> None:
    """An output_validation_failed is reconciled from error.details, with exactly one submission."""
    reset_submissions()
    async with Client(reconcile_server(mode).create_mcp_app()) as client:
        contract = cc.Contract(client)
        job_id = await contract.start_job({})
    assert job_id == first_job_id()
    assert submissions() == 1, "the client retried a job whose tool already ran"


@pytest.mark.parametrize("mode", MODES)
async def test_the_client_reconciles_a_validation_failure_over_stdio(mode: str) -> None:
    """Over stdio, the recovered id is the FIRST submission's, so a blind retry would fail here."""
    async with reconcile_stdio(mode) as client:
        contract = cc.Contract(client)
        job_id = await contract.start_job({})
    assert job_id == first_job_id(), "reconciled a later job than the first the tool created"


# The command-line entry point (`main`/`_run`) is the half R4's example actually ships. It builds
# its own transports, unlike the tests above, so these drive `main()` end to end: a broken
# transport cannot then hide behind a green library-path suite (round-3 B1).


def test_the_http_upload_download_client_carries_no_bearer_token() -> None:
    """M2: the plain client for uploads/downloads must not carry the /mcp bearer token."""
    http = cc._make_http("http://example.test:8302/mcp")
    assert "authorization" not in {name.lower() for name in http.headers}
    assert str(http.base_url) == "http://example.test:8302"


@pytest.mark.parametrize("mode", MODES)
def test_the_cli_runs_a_whole_job_over_stdio(
    mode: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The stdio `--command` transport connects and drives a job (B1: this crashed at connect)."""
    monkeypatch.chdir(ROOT)
    pages = make_pages(tmp_path / "pages", 2)
    command = f"{sys.executable} -m tests.stdio_launcher --tool-discovery {mode}"
    rc = cc.main(
        ["--transport", "stdio", "--mode", mode, "--command", command, "--pages", str(pages)]
    )
    assert rc == 0


@pytest.mark.parametrize("mode", MODES)
def test_the_cli_runs_a_whole_job_over_http(
    mode: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The HTTP entry point drives a job end to end through `main()` (token from the env)."""
    monkeypatch.setenv("SCANSCRIBE_MCP_TOKEN", TOKEN)
    pages = make_pages(tmp_path / "pages", 2)
    with http_process(tmp_path, "--tool-discovery", mode) as (_process, base):
        rc = cc.main(
            ["--transport", "http", "--mode", mode, "--url", f"{base}/mcp", "--pages", str(pages)]
        )
    assert rc == 0


def test_the_cli_reports_a_client_server_mode_mismatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`--mode eager` against a dynamic server exits 1 instead of failing inside the drive."""
    monkeypatch.chdir(ROOT)
    pages = make_pages(tmp_path / "pages", 1)
    command = f"{sys.executable} -m tests.stdio_launcher --tool-discovery dynamic"
    rc = cc.main(
        ["--transport", "stdio", "--mode", "eager", "--command", command, "--pages", str(pages)]
    )
    assert rc == 1
