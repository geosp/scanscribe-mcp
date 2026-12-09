"""A Docling server, with a fake document engine (Docling plan phase 01, tasks 2.1-2.5).

R3-R13. Nothing here imports PyTorch, Transformers or docling-core (R17).
"""

from __future__ import annotations

import contextlib
import importlib.util
import logging
import sys
import threading
import time
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
import scanscribe
from fastmcp import Client
from fastmcp.exceptions import ToolError
from pydantic import ValidationError
from scanscribe import DocumentResult, InputError

from scanscribe_mcp.config import AppConfig, ScanscribeMcpConfig
from scanscribe_mcp.jobs import JobState, Step
from scanscribe_mcp.ocr_service import OcrService
from scanscribe_mcp.results import job_fields
from scanscribe_mcp.server import ScanscribeMCPServer
from scanscribe_mcp.service import ScanscribeMCPService

from .fakes import FakeClock, FakeDocumentEngineFactory, FakeEngineFactory, make_pages
from .http_helpers import http_server
from .service_helpers import running_service, wait_for, wait_until


def docling(factory: FakeDocumentEngineFactory | None = None, **kwargs: Any) -> Any:
    return running_service(
        FakeEngineFactory(),
        document_engine_factory=factory or FakeDocumentEngineFactory(),
        engine="docling",
        **kwargs,
    )


def exported(factory: FakeDocumentEngineFactory, format: str) -> str:
    """What scanscribe itself writes for the pages the fake engines read."""
    pages = tuple(page for engine in factory.engines for page in engine.results)
    result = DocumentResult("fake-docling", "fake-revision", pages)
    return scanscribe.export_document(result, format)


def succeed(service: OcrService, folder: Path, **options: Any) -> str:
    job = service.start_job(input_path=str(folder), **options)
    done = wait_for(service, job.id)
    assert done.state is JobState.SUCCEEDED, done.error
    return job.id


# --- the engine setting and the start-up checks (task 2.1; D1, R12) ---------------------------


def test_docling_refuses_default_columns_above_one() -> None:
    with pytest.raises(ValidationError, match="DEFAULT_COLUMNS must be 1 with"):
        ScanscribeMcpConfig(engine="docling", default_columns=2)


def test_a_missing_docling_extra_stops_the_server(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = importlib.util.find_spec
    monkeypatch.setattr(
        importlib.util,
        "find_spec",
        lambda name, *a: None if name == "torch" else real(name, *a),
    )
    config = AppConfig(ocr=ScanscribeMcpConfig(engine="docling"))
    service = ScanscribeMCPService(config, FakeEngineFactory())
    server = ScanscribeMCPServer(config.server, service)
    monkeypatch.setattr(sys, "argv", ["scanscribe-mcp"])
    with caplog.at_level(logging.ERROR), pytest.raises(SystemExit) as exited:
        server.run()
    assert exited.value.code == 1
    assert "needs the docling extra (uv sync --extra docling)" in caplog.text
    assert "torch" in caplog.text
    assert service.ocr is None
    assert "torch" not in sys.modules  # found without importing (R17)


def test_the_check_is_skipped_for_an_injected_factory_and_for_paddle(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(importlib.util, "find_spec", lambda name, *a: None)
    docling_config = AppConfig(ocr=ScanscribeMcpConfig(engine="docling"))
    ScanscribeMCPService(
        docling_config, FakeEngineFactory(), FakeDocumentEngineFactory()
    ).check_engine_installed()
    ScanscribeMCPService(AppConfig(), FakeEngineFactory()).check_engine_installed()


# --- options (task 2.2; R6-R8) -----------------------------------------------------------------


def test_paddle_accepts_only_text(tmp_path: Path) -> None:
    folder = make_pages(tmp_path / "pages", 1)
    with running_service() as service:
        with pytest.raises(ValueError, match="'markdown' needs the Docling engine.*Paddle"):
            service.start_job(input_path=str(folder), format="markdown")
        with pytest.raises(ValueError, match="format must be one of text, markdown"):
            service.start_job(input_path=str(folder), format="html")
        job = service.start_job(input_path=str(folder), format="text")
        assert job.options.engine == "paddle" and job.options.lang == "en"


def test_docling_refuses_columns_and_lang(tmp_path: Path) -> None:
    folder = make_pages(tmp_path / "pages", 1)
    with docling() as service:
        with pytest.raises(ValueError, match="columns 2 is not accepted.*columns itself"):
            service.start_job(input_path=str(folder), columns=2)
        with pytest.raises(ValueError, match="lang is not accepted"):
            service.start_job(input_path=str(folder), lang="en")
        job = service.start_job(input_path=str(folder), columns=1)
        assert job.options.lang is None and job.options.columns == 1
        assert job.options.engine == "docling" and job.options.format == "text"


@contextlib.asynccontextmanager
async def stdio_client(
    document_factory: FakeDocumentEngineFactory | None = None, **ocr: Any
) -> AsyncIterator[Client[Any]]:
    """A client of an in-process stdio server with fake engines."""
    config = AppConfig(ocr=ScanscribeMcpConfig(**ocr))
    service = ScanscribeMCPService(config, FakeEngineFactory(), document_factory)
    server = ScanscribeMCPServer(config.server, service)
    service.initialize()
    try:
        async with Client(server.create_mcp_app()) as client:
            yield client
    finally:
        service.cleanup()


async def test_start_ocr_job_takes_format_on_docling(tmp_path: Path) -> None:
    folder = make_pages(tmp_path / "pages", 2)
    async with stdio_client(FakeDocumentEngineFactory(), engine="docling") as client:
        started = await client.call_tool(
            "start_ocr_job", {"input_path": str(folder), "format": "markdown"}
        )
        assert started.structured_content is not None
        message = started.structured_content["message"]
        assert "(Docling, dpi 200, format markdown)" in message
        with pytest.raises(ToolError, match="columns 2 is not accepted"):
            await client.call_tool("start_ocr_job", {"input_path": str(folder), "columns": 2})


async def test_start_ocr_job_refuses_markdown_on_paddle(tmp_path: Path) -> None:
    folder = make_pages(tmp_path / "pages", 1)
    async with stdio_client() as client:
        with pytest.raises(ToolError, match="needs the Docling engine"):
            await client.call_tool(
                "start_ocr_job", {"input_path": str(folder), "format": "markdown"}
            )


# --- running jobs (task 2.3; R3-R5, R13) -------------------------------------------------------


@pytest.mark.parametrize("format", ["text", "markdown"])
def test_the_result_equals_scanscribes_export(tmp_path: Path, format: str) -> None:
    folder = make_pages(tmp_path / "pages", 6)
    factory = FakeDocumentEngineFactory()
    with docling(factory) as service:
        job_id = succeed(service, folder, format=format)
        assert factory.engines[0].batches == [[1, 2, 3, 4], [5, 6]]  # read by extract_source
        whole = service.result(job_id)
        assert whole.text == exported(factory, format)
        assert whole.total_pages == 6


def test_a_markdown_page_range_keeps_its_page_numbers(tmp_path: Path) -> None:
    folder = make_pages(tmp_path / "pages", 4)
    with docling() as service:
        job_id = succeed(service, folder, format="markdown")
        part = service.result(job_id, 2, 3)
    assert part.text == (
        "<!-- page 2 -->\n\n## Heading 2\n\npage 2 gray 2\n\n"
        "<!-- page 3 -->\n\n## Heading 3\n\npage 3 gray 3"
    )
    assert (part.first_page, part.last_page, part.next_first_page) == (2, 3, None)


def test_a_text_page_range_is_cut_at_the_inline_limit(tmp_path: Path) -> None:
    folder = make_pages(tmp_path / "pages", 3)
    with docling(max_inline_chars=60) as service:
        job_id = succeed(service, folder)
        part = service.result(job_id, 2, 3)
    assert part.text == "--- Page 2 ---\nHeading 2\npage 2\ngray 2"
    assert part.next_first_page == 3


def test_output_path_writes_the_markdown(tmp_path: Path) -> None:
    folder = make_pages(tmp_path / "pages", 2)
    factory = FakeDocumentEngineFactory()
    with docling(factory) as service:
        job_id = succeed(service, folder, format="markdown")
        path, chars = service.write_result(job_id, str(tmp_path / "out.md"))
    assert path.read_text(encoding="utf-8") == exported(factory, "markdown")
    assert chars == len(exported(factory, "markdown"))


def test_the_engine_loads_once_and_reloads_after_an_error(tmp_path: Path) -> None:
    folder = make_pages(tmp_path / "pages", 2)

    def boom() -> None:
        raise RuntimeError("CUDA out of memory")

    factory = FakeDocumentEngineFactory()
    with docling(factory) as service:
        succeed(service, folder)
        succeed(service, folder)
        assert factory.calls == [None]
        factory.engines[0].hooks[3] = boom  # the third batch: the next job's first
        failed = wait_for(service, service.start_job(input_path=str(folder)).id)
        assert failed.state is JobState.FAILED and failed.error == "OCR failed (RuntimeError)"
        succeed(service, folder)
        assert factory.calls == [None, None]


def test_no_gpu_fails_the_job_not_the_server(tmp_path: Path) -> None:
    folder = make_pages(tmp_path / "pages", 1)
    message = "Granite Docling needs an NVIDIA GPU with CUDA; none is usable here"
    factory = FakeDocumentEngineFactory(error=InputError(message))
    with docling(factory) as service:
        job = wait_for(service, service.start_job(input_path=str(folder)).id)
        assert job.state is JobState.FAILED and job.error == message
        again = wait_for(service, service.start_job(input_path=str(folder)).id)
        assert again.state is JobState.FAILED and not service.stuck


# --- flagged pages (task 2.4; R9, D6) ----------------------------------------------------------


async def test_flagged_pages_are_reported_by_both_tools(tmp_path: Path) -> None:
    folder = make_pages(tmp_path / "pages", 3)
    factory = FakeDocumentEngineFactory(truncated=frozenset({2}), unreadable=frozenset({3}))
    async with http_server(tmp_path, document_factory=factory, engine="docling") as s:
        ocr = s.service.ocr
        assert ocr is not None
        ocr.local_paths = True  # a server-side input, so the test needs no upload
        job_id = ocr.start_job(input_path=str(folder), format="markdown").id
        status = await s.mcp.call_tool("get_ocr_job", {"job_id": job_id, "wait_s": 10})
        result = await s.mcp.call_tool("get_ocr_result", {"job_id": job_id})
    for reply in (status, result):
        assert reply.structured_content is not None
        assert reply.structured_content["truncated_pages"] == [2]
        assert reply.structured_content["unreadable_pages"] == [3]
        assert "cut off at the model's output limit" in reply.structured_content["message"]
    fields = status.structured_content
    assert fields is not None
    assert fields["engine"] == "docling" and fields["format"] == "markdown"
    assert "lang" not in fields and "columns" not in fields
    assert result.structured_content is not None
    assert result.structured_content["url"].endswith(f"/ocr-{job_id}.md")


async def test_a_markdown_result_downloads_as_markdown(tmp_path: Path) -> None:
    folder = make_pages(tmp_path / "pages", 1)
    async with http_server(
        tmp_path, document_factory=FakeDocumentEngineFactory(), engine="docling"
    ) as s:
        ocr = s.service.ocr
        assert ocr is not None
        ocr.local_paths = True  # a server-side input, so the test needs no upload
        job_id = succeed(ocr, folder, format="markdown")
        document = ocr.result_document(job_id)
        assert document is not None
        meta = ocr.store.metadata(document)  # type: ignore[union-attr]
        assert meta["format"] == "markdown" and "lang" not in meta
        response = await s.http.get(document.url)
    assert response.headers["content-type"] == "text/markdown; charset=utf-8"
    assert response.headers["content-disposition"].startswith("attachment")


def test_paddle_jobs_report_no_flagged_pages(tmp_path: Path) -> None:
    folder = make_pages(tmp_path / "pages", 1)
    with running_service() as service:
        job_id = succeed(service, folder)
        job = service.get_job(job_id)
    fields = job_fields(job, 0.0)
    assert "truncated_pages" not in fields and "engine" not in fields
    assert fields["lang"] == "en" and fields["columns"] == 1


# --- batches: the watchdog and cancel (task 2.5; R10, R11, D4) ---------------------------------


def test_the_watchdog_names_the_batch(tmp_path: Path) -> None:
    folder = make_pages(tmp_path / "pages", 6)
    clock = FakeClock()
    release = threading.Event()
    factory = FakeDocumentEngineFactory(hooks={2: lambda: release.wait(10) and None})
    with docling(factory, clock=clock, watchdog_interval_s=0.01, on_stuck=lambda: None) as service:
        job_id = service.start_job(input_path=str(folder)).id
        wait_until(service, job_id, Step.RECOGNIZING, page=6)
        clock.advance(601)
        job = wait_for(service, job_id)
        release.set()
    assert job.state is JobState.FAILED and job.error is not None
    assert job.error.startswith("the batch of pages 5 to 6 (reading it")
    assert "600 s" in job.error


def test_a_cancel_stops_after_the_batch(tmp_path: Path) -> None:
    folder = make_pages(tmp_path / "pages", 8)
    entered, release = threading.Event(), threading.Event()

    def hold() -> None:
        entered.set()
        release.wait(10)

    factory = FakeDocumentEngineFactory(hooks={1: hold})
    with docling(factory) as service:
        job_id = service.start_job(input_path=str(folder)).id
        assert entered.wait(10)
        service.cancel_job(job_id)
        release.set()
        job = wait_for(service, job_id)
    assert job.state is JobState.CANCELLED
    time.sleep(0.05)
    assert factory.engines[0].batches == [[1, 2, 3, 4]]


# --- agent-facing text follows the engine (task 3.1) -------------------------------------------


@pytest.mark.parametrize("engine", ["paddle", "docling"])
async def test_instructions_and_descriptions_follow_the_engine(tmp_path: Path, engine: str) -> None:
    async with stdio_client(FakeDocumentEngineFactory(), engine=engine) as client:
        detailed = (await client.call_tool("get_instructions", {})).structured_content
        assert detailed is not None
        text = detailed["result"]
        search = await client.call_tool("search_tools", {"query": "ocr job result cancel"})
        assert search.structured_content is not None
        tools = {hit["name"]: hit for hit in search.structured_content["result"]}
    start, result, cancel = (
        str(tools[name]) for name in ("start_ocr_job", "get_ocr_result", "cancel_ocr_job")
    )
    if engine == "docling":
        assert "Leave out lang and columns" in text and "<!-- page N -->" in text
        assert "after the batch of up to 4 pages" in text and "truncated_pages" in text
        assert "leave out lang and columns" in start and "format=markdown" in start
        assert "<!-- page N -->" in result and "unreadable_pages" in result
        assert "after the batch" in cancel
    else:
        assert "Optional: lang, dpi" in text and "before its next page" in text
        assert "markdown" not in text.lower()
        assert "writes only the text format" in start
        assert "<!-- page" not in result
        assert "before its next page" in cancel


# --- implementation review round 1 (I1, I2, I6) ------------------------------------------------


def test_the_three_extras_conflict() -> None:
    """R2: uv refuses any two engine builds together, through one conflicts rule."""
    import tomllib

    project = tomllib.loads((Path(__file__).parent.parent / "pyproject.toml").read_text())
    rules = [{item["extra"] for item in rule} for rule in project["tool"]["uv"]["conflicts"]]
    assert {"cpu", "gpu", "docling"} in rules
    assert {"cpu", "gpu", "docling"} <= set(project["project"]["optional-dependencies"])


def test_a_missing_torchvision_stops_the_server(monkeypatch: pytest.MonkeyPatch) -> None:
    # Every other module of the extra is "found"; only torchvision is missing.
    monkeypatch.setattr(
        importlib.util, "find_spec", lambda name, *a: None if name == "torchvision" else object()
    )
    service = ScanscribeMCPService(
        AppConfig(ocr=ScanscribeMcpConfig(engine="docling")), FakeEngineFactory()
    )
    with pytest.raises(ValueError, match="missing: torchvision"):
        service.check_engine_installed()


@pytest.mark.parametrize("engine", ["paddle", "docling"])
def test_dpi_limits_hold_on_both_engines(tmp_path: Path, engine: str) -> None:
    folder = make_pages(tmp_path / "pages", 1)
    with (
        running_service(
            FakeEngineFactory(), document_engine_factory=FakeDocumentEngineFactory(), engine=engine
        ) as service,
        pytest.raises(ValueError, match="dpi must be 72 to 400, got 500"),
    ):
        service.start_job(input_path=str(folder), dpi=500)
