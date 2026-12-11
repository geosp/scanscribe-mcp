"""Guards for the kit v0.4.0 adoption (D1; tasks 01/1.1 and 01/2.3).

Two adoption facts had no regression test: the FastMCP cap (a re-lock that lifts it breaks the
kit's internal hooks — notes.md#D1) and the "no response cache" claim behind task 01/2.3. Both
would otherwise only surface in the kit's own CI or never at all.
"""

from __future__ import annotations

from importlib.metadata import version

from scanscribe_mcp.config import AppConfig
from scanscribe_mcp.server import ScanscribeMCPServer
from scanscribe_mcp.service import ScanscribeMCPService

from .fakes import FakeEngineFactory


def test_fastmcp_is_capped_to_the_kit_window() -> None:
    resolved = tuple(int(part) for part in version("fastmcp").split(".")[:3])
    assert (4, 2, 4) <= resolved < (4, 3, 0), f"fastmcp {resolved} is outside the audited window"


def test_server_installs_no_caching_middleware() -> None:
    config = AppConfig()
    service = ScanscribeMCPService(config, FakeEngineFactory())
    assert ScanscribeMCPServer(config.server, service).create_middleware() == []
