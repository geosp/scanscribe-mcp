"""Run the real HTTP server with the **Docling** fake engine, for the Docling/HTTP subprocess tests.

    python -m tests.http_docling_launcher [--tool-discovery dynamic|eager]

Configuration comes from the environment (`MCP_PORT`, `SCANSCRIBE_MCP_TOKEN`, the output/work dirs),
as in `tests/http_launcher.py`, but the engine is Docling: the service is built with an injected
`FakeDocumentEngineFactory`, which stands in for `scanscribe.load_document_engine` so the run needs
no GPU, PyTorch or the `docling` extra. Test-only; production has no such hook.
"""

from __future__ import annotations

import logging
import sys

from scanscribe_mcp.config import AppConfig
from scanscribe_mcp.server import ScanscribeMCPServer
from scanscribe_mcp.service import ScanscribeMCPService

from . import discovery
from .fakes import FakeDocumentEngineFactory, FakeEngineFactory


def main() -> None:
    logging.basicConfig(level=logging.INFO, stream=sys.stderr)
    config = AppConfig()
    config.server.transport = "http"
    config.server.tool_discovery = discovery.parse_mode(sys.argv)
    config.ocr.engine = "docling"
    service = ScanscribeMCPService(config, FakeEngineFactory(), FakeDocumentEngineFactory())
    ScanscribeMCPServer(config.server, service).run()


if __name__ == "__main__":
    main()
