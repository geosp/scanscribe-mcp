"""scanscribe-mcp: OCR scanned PDFs and page images into page-marked text over MCP.

Run it with:
    scanscribe-mcp                # stdio
    scanscribe-mcp --mode stdio
    scanscribe-mcp --mode http    # needs SCANSCRIBE_MCP_TOKEN, or --no-auth

Over stdio, stdout carries the MCP protocol: nothing here prints, and logs go to stderr (D10).
"""

from __future__ import annotations

import logging

from fastmcp.server.auth import TokenVerifier
from mcp_service_kit import BaseMCPServer, create_main_with_modes
from pydantic import SecretStr

from . import __version__
from .auth import BearerTokenVerifier
from .config import AppConfig
from .service import ScanscribeMCPService

logger = logging.getLogger(__name__)

INTRODUCTION = """\
This server OCRs scanned books: a PDF, or a folder of page images (png, jpg, tif, bmp, webp),
{output}

OCR takes minutes for a chapter, so it runs as a job, one job at a time on this server:
"""

STDIO_STEPS = """\
1. start_ocr_job(input_path=...) with the absolute path of a PDF or an image folder on this
   machine. {options}
   It returns a job_id at once.
2. get_ocr_job(job_id, wait_s=60) until the state is succeeded, failed, cancelled or expired.
   While running it shows the step (checking pages, loading engine, recognizing), the page and
   the total. The first job may take longer while the OCR engine and its models load.
3. get_ocr_result(job_id) returns the text inline when it is short enough. For a long result,
   ask for page ranges with first_page and last_page, or pass output_path (an absolute path)
   to save the whole text to a file on this machine.
{cancel} Other jobs wait in a queue, in order.
"""

HTTP_STEPS = """\
1. create_upload_link() gives a short-lived, upload-only link. Give it to the user to open in a
   browser, or upload with curl as it shows: page images, one PDF, or one zip of page images.
   Never ask the user for the server's token. check_upload(upload_id, wait_s=60) shows what
   arrived.
2. start_ocr_job(upload_id=...) once the files are there; or start_ocr_job(document=...) with
   the id of an uploaded PDF or zip, to OCR it again. {options}
   It returns a job_id at once. Images are read in natural name order (p2 before p10).
3. get_ocr_job(job_id, wait_s=60) until the state is succeeded, failed, cancelled or expired.
   While running it shows the step (checking pages, loading engine, recognizing), the page and
   the total. The first job may take longer while the OCR engine and its models load.
4. get_ocr_result(job_id) returns the text inline when it is short enough, and always a
   download URL for the whole text. For a long result, ask for page ranges with first_page and
   last_page, or give the user the URL.
{cancel} Other jobs wait in a queue, in order.
"""

ENGINE_TEXT = {
    "paddle": {
        "output": "into page-marked text where each page starts with a `--- Page N ---` line.",
        "options": "Optional: lang, dpi (higher for small print), columns (pages with 2+ text\n"
        "   columns).",
        "cancel": "cancel_ocr_job(job_id) stops a job before its next page.",
    },
    "docling": {
        "output": "with the Granite Docling model, which reads whole pages, columns included,\n"
        "into page-marked text (each page starts with `--- Page N ---`) or Markdown\n"
        "(each page starts with `<!-- page N -->`), or JSON: every block with its kind,\n"
        "reading order, table rows and bounding box, following the schema in the MCP resource\n"
        "scanscribe://schemas/document-v1.json. A finished job lists truncated_pages\n"
        "(cut off at the model's output limit) and unreadable_pages (left empty); check\n"
        "those pages in the source.",
        "options": "Optional: dpi (higher for small print), format (text, markdown for\n"
        "   headings, lists and tables, or json to tell running heads, page numbers and\n"
        "   footnotes from the body). Leave out lang and columns: Docling needs neither.",
        "cancel": "cancel_ocr_job(job_id) stops a job after the batch of up to 4 pages being read.",
    },
}


def instructions(engine: str, transport: str) -> str:
    """The detailed instructions for this server's engine and transport (Docling plan task 3.1)."""
    steps = HTTP_STEPS if transport == "http" else STDIO_STEPS
    return (INTRODUCTION + steps).format(**ENGINE_TEXT[engine])


INSTRUCTIONS = instructions("paddle", "stdio")
HTTP_INSTRUCTIONS = instructions("paddle", "http")

HTTP_BOOTSTRAP = """\
OCRs scanned PDFs and page images into page-marked text with scanscribe.

This server's tools are not listed in full. To use them:

1. Call get_instructions before your first tool call to receive the detailed usage guidance for \
this service.
2. Call search_tools with a description of the task to find the tools you need.
3. Call call_tool with the tool's name and arguments to run a discovered tool.

Never ask the user for the server's token: give the user the upload link from create_upload_link \
instead.
"""


class ScanscribeMCPServer(BaseMCPServer):
    @property
    def service_title(self) -> str:
        return "scanscribe MCP Server"

    @property
    def service_description(self) -> str:
        return "OCRs scanned PDFs and page images into page-marked text with scanscribe."

    @property
    def service_version(self) -> str:
        return __version__

    @property
    def instructions(self) -> str:
        service = self.service
        assert isinstance(service, ScanscribeMCPService)
        return instructions(service.config.ocr.engine, self.config.transport)

    def bootstrap_instructions(self) -> str | None:
        """Over HTTP, keep the token rule in the initialize-time text.

        Kit 0.3's dynamic discovery sends only bootstrap instructions at initialization and
        holds the detailed instructions behind get_instructions. The text below is the kit's
        derived bootstrap with the one safety rule a client must not miss appended; over stdio
        there is no token, so the kit's derived text is kept (return None).
        """
        return HTTP_BOOTSTRAP if self.config.transport == "http" else None

    @property
    def _token(self) -> SecretStr | None:
        service = self.service
        assert isinstance(service, ScanscribeMCPService)
        return service.config.ocr.token

    def create_auth_provider(self) -> TokenVerifier | None:
        """The bearer token on /mcp (D8, R19). Without one the kit refuses to serve HTTP."""
        token = self._token
        return BearerTokenVerifier(token) if token and token.get_secret_value() else None

    def run_http_transport(self) -> None:
        """The kit's HTTP run, with uvicorn's access log off: its lines would hold upload
        tokens and document ids, which are in the paths (D8, R22)."""
        assert self._mcp_app is not None
        logger.info("Starting %s with HTTP transport", self.service_title)
        logger.info("MCP endpoint: %s", self.http_endpoint_url())
        self._mcp_app.run(
            transport="http",
            host=self.config.host,
            port=self.config.port,
            log_level=logging.getLevelName(logging.getLogger().getEffectiveLevel()).lower(),
            uvicorn_config={"access_log": False},
        )

    def validate_configuration(self) -> None:
        service = self.service
        assert isinstance(service, ScanscribeMCPService)
        service.check_engine_installed()
        token = self._token
        if (
            self.config.transport == "http"
            and self.config.auth_enabled
            and (token is None or not token.get_secret_value())
        ):
            raise ValueError(
                "SCANSCRIBE_MCP_TOKEN must be set for HTTP transport (or pass --no-auth)"
            )


main = create_main_with_modes(
    ScanscribeMCPServer,
    ScanscribeMCPService,
    AppConfig,
    "scanscribe-mcp",
    "scanscribe-mcp - OCR scanned PDFs and page images over MCP",
)


if __name__ == "__main__":
    main()
