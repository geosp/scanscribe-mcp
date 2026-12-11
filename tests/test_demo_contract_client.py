"""The typed-contract example client drives a real job and reconciles a validation failure (R4).

The client lives in `docs/demos/2026-12-11-typed-contract-client/check_client.py`. The whole-job
check runs it against the real fake-engine server through the in-process client and a real stdio
subprocess, in both discovery modes (R4 scenario 1, R9: fake engines, no GPU). The reconciliation
check runs the client's start path against the throwaway `tests.demo_probe` server, whose
``start_ocr_job`` reply breaks its own schema, and proves the client recovers the job id from
``error.details.structured_content`` and submits exactly once — no blind retry (R4 scenario 2).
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
from fastmcp.client.transports import StdioTransport

from . import discovery
from .demo_probe import PROBE_JOB_ID, reconcile_server, reset_submissions, submissions
from .fakes import make_pages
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


@pytest.mark.parametrize("mode", MODES)
async def test_the_client_drives_a_whole_job_in_process(mode: str, tmp_path: Path) -> None:
    """Every non-error reply of a whole job validates against the advertised schema."""
    pages = make_pages(tmp_path / "pages", 3)
    async with stdio_client(tool_discovery=mode) as client:
        contract = cc.Contract(client)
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
        result = await cc.drive_job(contract, pages=pages, fmt="text", engine="paddle")
        assert result["pages"] >= 1
        assert result["job_id"]


@pytest.mark.parametrize("mode", MODES)
async def test_the_client_reconciles_a_validation_failure_in_process(mode: str) -> None:
    """An output_validation_failed is reconciled from error.details, with exactly one submission."""
    reset_submissions()
    async with Client(reconcile_server(mode).create_mcp_app()) as client:
        contract = cc.Contract(client)
        job_id = await contract.start_job({})
    assert job_id == PROBE_JOB_ID
    assert submissions() == 1, "the client retried a job whose tool already ran"


@pytest.mark.parametrize("mode", MODES)
async def test_the_client_reconciles_a_validation_failure_over_stdio(mode: str) -> None:
    """The reconciliation path also recovers the job id over a real stdio subprocess."""
    async with reconcile_stdio(mode) as client:
        contract = cc.Contract(client)
        job_id = await contract.start_job({})
    assert job_id == PROBE_JOB_ID
