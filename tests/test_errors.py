"""Every caller-facing failure reaches the client as a coded error result (phase 02 task 3.2).

D4's rule is one mapper, no per-tool handlers: a ``ValueError`` that carries a code becomes an
error ``ToolResult`` with the ``{"error": {code, message, details?}}`` envelope; anything else is
text-only ``"<tool> failed (<class>)"`` (its text or a traceback fastmcp would log may hold a
server path — R22). These cases drive the *real* tools to every code, prove the unmapped branch
stays text-only and path-free, prove a raised ``ToolError`` and a returned error result look
identical on the wire in either discovery mode, and hold the mapper to its one home.
"""

from __future__ import annotations

import asyncio
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import pytest
from fastmcp import Client

from scanscribe_mcp import errors

from .contract_fixtures import inproc
from .error_probe import RAISES, RETURNS, TEXT, parity_server
from .fakes import FakeDocumentEngineFactory, FakeEngineFactory, make_pages
from .http_helpers import http_server, new_link

MODES = ["dynamic", "eager"]


async def err(client: Client[Any], tool: str, **arguments: Any) -> Any:
    """Call a tool and hand back the result even when it is an error (default raises)."""
    return await client.call_tool(tool, arguments, raise_on_error=False)


def check(result: Any, code: str, text_sub: str = "") -> dict[str, Any]:
    """Assert an error result carries ``code`` and a matching message; return its ``error`` dict."""
    assert result.is_error, f"expected an error result, got a success: {result}"
    error = result.structured_content["error"]
    assert error["code"] == code
    assert error["message"] == result.content[0].text
    if text_sub:
        assert text_sub in error["message"], error["message"]
    return error


async def wait_state(client: Client[Any], job_id: str, state: str) -> None:
    for _ in range(2000):
        status = (await err(client, "get_ocr_job", job_id=job_id)).structured_content
        if status["state"] == state:
            return
        await asyncio.sleep(0.01)
    raise AssertionError(f"job never reached {state}")


# --- unknown ids -------------------------------------------------------------------------------


async def test_unknown_job_maps_to_a_code_on_both_job_tools() -> None:
    async with inproc() as (_service, client):
        missing = "f" * 32
        for tool in ("get_ocr_job", "cancel_ocr_job"):
            error = check(await err(client, tool, job_id=missing), "unknown_job")
            assert error["details"] == {"job_id": missing}


async def test_unknown_upload_maps_to_a_code() -> None:
    async with http_server(Path("/tmp/kilo/err_unknown")) as s:
        missing = "a" * 32
        check(
            await err(s.mcp, "check_upload", upload_id=missing),
            "unknown_upload",
        )
        check(
            await err(s.mcp, "start_ocr_job", upload_id=missing),
            "unknown_upload",
        )


# --- the queue and the stuck service -----------------------------------------------------------


async def test_queue_full_carries_its_limit(tmp_path: Path) -> None:
    load = threading.Event()
    held = FakeEngineFactory(on_load=lambda: load.wait(30) and None)
    async with inproc(held, max_queued=1) as (service, client):
        ocr = service.ocr
        assert ocr is not None
        first = (
            await err(client, "start_ocr_job", input_path=str(make_pages(tmp_path / "q1", 1)))
        ).structured_content["job_id"]
        while ocr.table.running() is None:
            await asyncio.sleep(0.005)
        await err(client, "start_ocr_job", input_path=str(make_pages(tmp_path / "q2", 1)))
        error = check(
            await err(client, "start_ocr_job", input_path=str(make_pages(tmp_path / "q3", 1))),
            "queue_full",
            "queue is full",
        )
        assert error["details"] == {"max_queued": 1}
        load.set()
        await wait_state(client, first, "succeeded")


async def test_a_stuck_service_refuses_new_jobs() -> None:
    async with inproc() as (service, client):
        ocr = service.ocr
        assert ocr is not None
        ocr._stuck = True
        check(
            await err(
                client, "start_ocr_job", input_path=str(make_pages(Path("/tmp/kilo/err_stuck"), 1))
            ),
            "service_stuck",
            "restart the server",
        )


# --- a job that isn't ready --------------------------------------------------------------------


async def test_result_before_success_is_job_not_ready() -> None:
    async with inproc() as (_service, client):
        broken = make_pages(Path("/tmp/kilo/err_notready"), 1)
        (broken / "p1.png").write_bytes(b"not a png")
        job_id = (await err(client, "start_ocr_job", input_path=str(broken))).structured_content[
            "job_id"
        ]
        await err(client, "get_ocr_job", job_id=job_id, wait_s=30)
        check(
            await err(client, "get_ocr_result", job_id=job_id),
            "job_not_ready",
            "has no result",
        )


# --- transport and path rules ------------------------------------------------------------------


async def test_upload_tools_on_stdio_need_http() -> None:
    async with inproc() as (_service, client):
        check(await err(client, "create_upload_link"), "needs_http", "needs the HTTP server")
        check(await err(client, "check_upload", upload_id="x" * 32), "needs_http")
        check(await err(client, "start_ocr_job", upload_id="x" * 32), "needs_http")


async def test_local_paths_are_refused_when_turned_off() -> None:
    async with inproc(allow_local_paths=False) as (_service, client):
        check(
            await err(
                client, "start_ocr_job", input_path=str(make_pages(Path("/tmp/kilo/err_local"), 1))
            ),
            "local_paths_disabled",
            "turned off",
        )


async def test_input_path_is_refused_over_http() -> None:
    async with http_server(Path("/tmp/kilo/err_http_path")) as s:
        check(
            await err(s.mcp, "start_ocr_job", input_path="/home/someone/scan.pdf"),
            "local_paths_disabled",
            "not accepted over HTTP",
        )


# --- upload-link state on start ----------------------------------------------------------------


async def test_starting_a_busy_link_is_upload_link_busy() -> None:
    async with http_server(Path("/tmp/kilo/err_busy")) as s:
        _url, upload_id = await new_link(s)
        ocr = s.service.ocr
        assert ocr is not None and ocr.uploads is not None
        grant = ocr.uploads.get(upload_id)
        assert grant is not None
        grant.requests = 1
        check(
            await err(s.mcp, "start_ocr_job", upload_id=upload_id),
            "upload_link_busy",
            "still arriving",
        )


async def test_starting_an_empty_open_link_is_upload_link_open() -> None:
    async with http_server(Path("/tmp/kilo/err_open")) as s:
        _url, upload_id = await new_link(s)
        check(
            await err(s.mcp, "start_ocr_job", upload_id=upload_id),
            "upload_link_open",
            "no file has been uploaded",
        )


async def test_too_many_open_links_is_open_links_exceeded(tmp_path: Path) -> None:
    async with http_server(tmp_path, upload_link_max_active=1) as s:
        await err(s.mcp, "create_upload_link")
        error = check(
            await err(s.mcp, "create_upload_link"),
            "open_links_exceeded",
            "open upload links",
        )
        assert error["details"] == {"max_links": 1}


# --- argument and engine checks ----------------------------------------------------------------


async def test_no_input_and_out_of_range_dpi_are_invalid_arguments() -> None:
    folder = str(make_pages(Path("/tmp/kilo/err_args"), 1))
    async with inproc() as (_service, client):
        check(
            await err(client, "start_ocr_job"),
            "invalid_arguments",
            "exactly one input",
        )
        check(
            await err(client, "start_ocr_job", input_path=folder, dpi=999_999),
            "invalid_arguments",
            "dpi must be",
        )


async def test_options_the_engine_rejects_are_engine_option() -> None:
    folder = str(make_pages(Path("/tmp/kilo/err_engine"), 1))
    async with inproc() as (_service, client):
        check(
            await err(client, "start_ocr_job", input_path=folder, format="json"),
            "engine_option",
            "needs the Docling engine",
        )
    async with inproc(document_factory=FakeDocumentEngineFactory(), engine="docling") as (
        _s,
        client,
    ):
        check(
            await err(client, "start_ocr_job", input_path=folder, lang="en"),
            "engine_option",
            "not accepted on this server",
        )


# --- the unmapped branch -----------------------------------------------------------------------


async def test_an_unmapped_failure_is_text_only_and_path_free(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret = "/srv/books/chapter.pdf"

    async with inproc() as (service, client):

        def boom(**_kwargs: Any) -> Any:
            raise RuntimeError(f"engine died reading {secret}")

        ocr = service.ocr
        assert ocr is not None
        monkeypatch.setattr(ocr, "start_job", boom)
        result = await err(
            client, "start_ocr_job", input_path=str(make_pages(Path("/tmp/kilo/err_unmapped"), 1))
        )
        assert result.is_error
        assert result.structured_content is None, (
            "an unmapped failure must not leak structured content"
        )
        assert result.content[0].text == "start_ocr_job failed (RuntimeError)"
        assert secret not in result.content[0].text


async def test_an_unmapped_value_error_is_text_only(monkeypatch: pytest.MonkeyPatch) -> None:
    """D4: only the coded classes get the envelope; a bare ``ValueError`` stays text-only."""

    async with inproc() as (service, client):

        def boom(**_kwargs: Any) -> Any:
            raise ValueError("a caller mistake, or a pydantic ValidationError in disguise")

        ocr = service.ocr
        assert ocr is not None
        monkeypatch.setattr(ocr, "start_job", boom)
        result = await err(
            client, "start_ocr_job", input_path=str(make_pages(Path("/tmp/kilo/err_bare"), 1))
        )
        assert result.is_error
        assert result.structured_content is None, (
            "an unmapped ValueError must not get a code envelope"
        )
        assert result.content[0].text == "start_ocr_job failed (ValueError)"


# --- raise vs return reach a client identically (task 02/3.2) ----------------------------------


@asynccontextmanager
async def probe_client(mode: str) -> AsyncIterator[Client[Any]]:
    async with Client(parity_server(mode).create_mcp_app()) as client:
        yield client


@pytest.mark.parametrize("mode", MODES)
async def test_a_raised_toolerror_and_a_returned_error_look_identical(mode: str) -> None:
    async with probe_client(mode) as client:
        raised = await client.call_tool(RAISES, {}, raise_on_error=False)
        returned = await client.call_tool(RETURNS, {}, raise_on_error=False)

    for result in (raised, returned):
        assert result.is_error
        assert result.content[0].text == TEXT
        assert result.structured_content is None
    assert (raised.is_error, raised.content[0].text) == (
        returned.is_error,
        returned.content[0].text,
    )


# --- the taxonomy and its single home ----------------------------------------------------------


def test_the_code_set_is_the_documented_one_and_unique() -> None:
    documented = {
        "unknown_job",
        "unknown_upload",
        "queue_full",
        "service_stuck",
        "job_not_ready",
        "needs_http",
        "local_paths_disabled",
        "upload_link_busy",
        "upload_link_open",
        "open_links_exceeded",
        "invalid_arguments",
        "engine_option",
    }
    found = {
        value.code
        for value in vars(errors).values()
        if isinstance(value, type) and issubclass(value, errors.ToolProblem)
    }
    assert found == documented


def test_the_error_mapper_lives_in_exactly_one_module() -> None:
    """No tool grows its own handler: the error flag and envelope appear only in ``results.py``.

    ``is_error=True`` and ``structured_content=`` mark the mapper; ``raise ToolError`` would
    bypass it (a raise carries no structured content). None may appear outside the one mapper.
    """
    package = Path(errors.__file__).parent
    flagged = {
        path.name
        for path in package.rglob("*.py")
        if "is_error=True" in path.read_text() or "structured_content=" in path.read_text()
    }
    assert flagged == {"results.py"}
    raisers = {path.name for path in package.rglob("*.py") if "raise ToolError" in path.read_text()}
    assert raisers == set()
