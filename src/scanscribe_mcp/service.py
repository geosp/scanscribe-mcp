"""The MCP service for scanscribe-mcp (D1).

Builds the OCR service, starts its worker in `initialize()` and stops it in `cleanup()`, and
registers the tools from features/*/tool.py. Over HTTP it also builds the document store and
the upload links, serves stored documents at /documents/<id>/<filename> (D6), and takes uploads
at /upload/<token> (POST, or GET for a browser form) (D7, D8).
"""

from __future__ import annotations

import importlib
import importlib.util
import logging
import os
import pkgutil
from pathlib import Path

import scanscribe
from fastmcp import FastMCP
from mcp_service_kit import BaseService
from starlette.requests import ClientDisconnect, Request
from starlette.responses import (
    FileResponse,
    HTMLResponse,
    JSONResponse,
    PlainTextResponse,
    Response,
)

from .config import AppConfig
from .documents import DocumentStore
from .ocr_service import (
    SCHEMA_FILE,
    SCHEMA_URI,
    DocumentEngineFactory,
    EngineFactory,
    OcrService,
)
from .uploads import UploadError, UploadLinks, UploadReceiver, WorkDir

logger = logging.getLogger(__name__)

MULTIPART_OVERHEAD = 64 * 1024
"""Bytes a multipart request may hold beyond its files: boundaries, headers, small fields."""

LINK_GONE_PAGE = (
    "<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'>"
    "<title>Upload link expired</title><body style='font:15px system-ui;max-width:640px;"
    "margin:2rem auto;padding:0 16px'><h1>This upload link is invalid or expired</h1>"
    "<p>Links work for a few minutes and a limited number of files. "
    "Ask the assistant for a new one.</p>"
)


DOCLING_MODULES = ("torch", "torchvision", "transformers", "docling_core")
"""What the `docling` extra installs and scanscribe imports to load Docling."""

STUCK_EXIT_CODE = 70
"""The exit code of an HTTP server whose page hung (R28): its supervisor restarts it."""


def exit_when_stuck() -> None:
    """Over HTTP, a hung page ends the process, so compose's restart policy recovers it (R28).

    The worker may be stuck inside the engine, so no graceful shutdown is tried: the watchdog
    has already failed the job and logged its id; the logs are flushed, then the process ends.
    """
    logger.critical("a page hung; exiting with code %d so the server restarts", STUCK_EXIT_CODE)
    for handler in logging.getLogger().handlers:
        handler.flush()
    os._exit(STUCK_EXIT_CODE)


class ScanscribeMCPService(BaseService):
    """Each package in features/ with a tool.py exposing register_tool(mcp, ocr) adds one tool.

    `engine_factory` is `scanscribe.load_engine` and `document_engine_factory`
    `scanscribe.load_document_engine` in production; tests pass fakes (D3; Docling plan D5).
    """

    def __init__(
        self,
        config: AppConfig,
        engine_factory: EngineFactory | None = None,
        document_engine_factory: DocumentEngineFactory | None = None,
    ) -> None:
        self.config = config
        self.engine_factory: EngineFactory = engine_factory or scanscribe.load_engine
        self.document_engine_injected = document_engine_factory is not None
        self.document_engine_factory: DocumentEngineFactory = (
            document_engine_factory or scanscribe.load_document_engine
        )
        self.ocr: OcrService | None = None
        self.work_dir: WorkDir | None = None

    def initialize(self) -> None:
        if self.ocr is not None:
            return
        store = uploads = work_dir = None
        ocr = self.config.ocr
        if self.config.server.transport == "http":
            work_dir = WorkDir(ocr.work_dir)
            removed = work_dir.acquire()  # refuses to start if another server holds it (D12)
            self.work_dir = work_dir
            if removed:
                logger.info("deleted %d job folders left by an earlier run", removed)
            store = DocumentStore(ocr.output_dir, self.config.base_url)
            store.ensure_directory()
            uploads = UploadLinks(
                ocr.upload_link_ttl_s, ocr.upload_link_max_active, ocr.max_upload_bytes
            )
        self.ocr = OcrService(
            self.config.ocr,
            self.engine_factory,
            document_engine_factory=self.document_engine_factory,
            local_paths=self.config.local_paths_allowed,
            transport=self.config.server.transport,
            store=store,
            uploads=uploads,
            work_dir=work_dir,
            on_stuck=exit_when_stuck if self.config.server.transport == "http" else None,
        )
        self.ocr.start()
        logger.info(
            "OCR worker started; engine %s; languages %s; local paths %s",
            ocr.engine,
            ",".join(ocr.langs) if ocr.engine == "paddle" else "-",
            "allowed" if self.config.local_paths_allowed else "disabled",
        )

    def cleanup(self) -> None:
        if self.ocr is not None:
            self.ocr.stop()
            self.ocr = None
        if self.work_dir is not None:
            self.work_dir.release()
            self.work_dir = None

    def check_engine_installed(self) -> None:
        """A Docling server needs the `docling` extra; find it without importing it (Docling plan
        D1, R12, R17). Skipped when a factory is injected; Paddle gets no check (R1)."""
        if self.config.ocr.engine != "docling" or self.document_engine_injected:
            return
        missing = [name for name in DOCLING_MODULES if importlib.util.find_spec(name) is None]
        if missing:
            raise ValueError(
                "SCANSCRIBE_MCP_ENGINE=docling needs the docling extra (uv sync --extra docling), "
                f"which is not installed (missing: {', '.join(missing)})"
            )

    def get_service_name(self) -> str:
        return "scanscribe"

    def register_mcp_tools(self, mcp: FastMCP) -> None:
        if self.ocr is None:
            raise RuntimeError("initialize() must run before the tools are registered")
        features_package = f"{__package__}.features"
        features_path = Path(__file__).parent / "features"
        for _, feature_name, is_pkg in sorted(pkgutil.iter_modules([str(features_path)])):
            if not is_pkg:
                continue
            tool_module = importlib.import_module(f"{features_package}.{feature_name}.tool")
            tool_module.register_tool(mcp, self.ocr)
            logger.info("Registered tool from feature: %s", feature_name)
        if self.ocr.engine == "docling":
            self._register_schema(mcp)
        if self.ocr.store is not None:
            self._register_document_route(mcp, self.ocr.store)
        if self.ocr.store is not None and self.ocr.uploads is not None:
            self._register_upload_routes(mcp, self.ocr.uploads, self.ocr.store)

    def _register_schema(self, mcp: FastMCP) -> None:
        """The JSON results' schema, on Docling servers only: Paddle never writes JSON (JSON plan
        D4, R10)."""
        schema = SCHEMA_FILE.read_text()

        @mcp.resource(
            SCHEMA_URI,
            name="document-v1.json",
            description="JSON Schema of a Docling job's JSON result (format=json): pages, and "
            "per page its blocks with kind, text, reading order, heading level, table rows and "
            "bounding box",
            mime_type="application/schema+json",
        )
        def document_schema() -> str:
            return schema

    def _register_document_route(self, mcp: FastMCP, store: DocumentStore) -> None:
        @mcp.custom_route(
            "/documents/{doc_id}/{filename}", methods=["GET"], include_in_schema=False
        )
        async def get_document(request: Request) -> Response:
            doc_id, filename = request.path_params["doc_id"], request.path_params["filename"]
            path = store.path_for(doc_id, filename)
            document = store.get(doc_id) if path is not None else None
            if path is None or document is None:
                return PlainTextResponse("Not found", status_code=404)
            return FileResponse(path, media_type=document.mime_type, filename=path.name)

    def _register_upload_routes(
        self, mcp: FastMCP, links: UploadLinks, store: DocumentStore
    ) -> None:
        max_file_bytes = self.config.ocr.max_file_bytes
        upload_page = (Path(__file__).parent / "upload_page.html").read_text()

        @mcp.custom_route("/upload/{token}", methods=["GET"], include_in_schema=False)
        async def upload_form(request: Request) -> Response:
            if links.for_token(request.path_params["token"]) is None:
                return HTMLResponse(LINK_GONE_PAGE, status_code=404)
            return HTMLResponse(upload_page)

        @mcp.custom_route("/upload/{token}", methods=["POST"], include_in_schema=False)
        async def upload(request: Request) -> Response:
            # The link itself is the credential: no Authorization header. It is checked only
            # here, when the request starts, so an upload that began in time may end after
            # the link expires (R15).
            grant = links.for_token(request.path_params["token"])
            if grant is None:
                return JSONResponse(
                    {"error": "this upload link is invalid, expired or used up"}, status_code=404
                )
            try:
                declared = int(request.headers.get("content-length") or 0)
            except ValueError:
                return JSONResponse({"error": "invalid Content-Length"}, status_code=400)
            if (
                declared
                > min(grant.remaining * max_file_bytes, grant.remaining_bytes) + MULTIPART_OVERHEAD
            ):
                return JSONResponse(
                    {"error": f"too large: each file may be at most {max_file_bytes} bytes, "
                     f"and this link takes {grant.remaining_bytes} more bytes"},
                    status_code=413,
                )  # fmt: skip
            # From here the link is busy: start_ocr_job refuses until this request is answered,
            # even before any part header is parsed (R29).
            links.open_request(grant)
            try:
                receiver = UploadReceiver(
                    links, grant, store, request.headers.get("content-type", ""), max_file_bytes
                )
                stored = await receiver.receive(request.stream())
            except UploadError as exc:
                logger.info("upload %s refused (%d)", grant.upload_id, exc.status)
                return JSONResponse({"error": exc.message}, status_code=exc.status)
            except ClientDisconnect:
                logger.info("upload %s: the client went away", grant.upload_id)
                return Response(status_code=400)
            except Exception as exc:
                # Its text may hold a stored path with the uploaded name: log the class (R22).
                logger.warning("upload %s failed (%s)", grant.upload_id, type(exc).__name__)
                return JSONResponse(
                    {"error": "the server could not store the upload; try again"},
                    status_code=500,
                )
            finally:
                links.end_request(grant)
            logger.info(
                "upload %s: stored %d file(s), %d bytes",
                grant.upload_id,
                len(stored),
                sum(document.size for document in stored),
            )
            return JSONResponse(
                {
                    "files": [{"filename": d.filename, "size": d.size} for d in stored],
                    "remaining": grant.remaining if links.open(grant) else 0,
                }
            )
