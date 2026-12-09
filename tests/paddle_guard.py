"""Fail the test session if an OCR engine stack was imported (R24; Docling plan R17).

Tests use fake engines only, so PaddlePaddle, PaddleOCR, PyTorch, Transformers and docling-core
may never be in sys.modules, nor scanscribe's Docling adapter. conftest.py
imports the hook from here; test_paddle_guard.py runs it in a separate session.
"""

from __future__ import annotations

import sys

import pytest

ENGINE_MODULES = frozenset(
    {"paddle", "paddleocr", "torch", "torchvision", "transformers", "docling_core"}
)
ADAPTER_MODULES = frozenset({"scanscribe.docling_engine"})


def imported_engine_modules() -> list[str]:
    return sorted(
        name
        for name in sys.modules
        if name.split(".")[0] in ENGINE_MODULES or name in ADAPTER_MODULES
    )


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    found = imported_engine_modules()
    if not found:
        return
    reporter = session.config.pluginmanager.get_plugin("terminalreporter")
    message = f"R24: the tests imported the OCR engine: {', '.join(found)}"
    if reporter is not None:
        reporter.write_line(message, red=True, bold=True)
    else:
        print(message, file=sys.stderr)
    session.exitstatus = pytest.ExitCode.TESTS_FAILED
