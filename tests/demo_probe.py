"""A throwaway kit server whose ``start_ocr_job`` reply breaks its own schema (R4, task 1.1).

The happy-path job runs against the real fake-engine server. This proves the *other* half of R4:
the example client reconciles an ``output_validation_failed`` from ``start_ocr_job`` instead of
retrying blindly. It registers one tool named ``start_ocr_job`` under the real ``JobReply``
``outputSchema`` but returns a payload with one stray key — which ``extra="forbid"`` rejects — so
the kit's ``OutputValidationMiddleware`` (added by the same ``create_mcp_app`` the production server
uses) replaces the success with ``error.code == "output_validation_failed"`` whose
``error.details.structured_content`` is the rejected reply, including a real ``job_id``. A
submission counter lets the test assert the client did not submit the job twice.
"""

from __future__ import annotations

from fastmcp import FastMCP
from fastmcp.tools import ToolResult
from mcp_service_kit import BaseMCPServer, BaseServerConfig, BaseService

from scanscribe_mcp.models import JobReply

# The job id the fake ``start_ocr_job`` "created" before its reply was rejected. Each submission
# appends the running count, so a client that reconciles a later job (or retried) is detectable even
# over a subprocess, where the counter itself is not observable to the test.
PROBE_JOB_ID = "job-probe-already-created-0123456789"

_submissions = 0


def submissions() -> int:
    return _submissions


def first_job_id() -> str:
    """The id the very first submission created — what a no-retry client must recover."""
    return f"{PROBE_JOB_ID}-1"


def reset_submissions() -> None:
    global _submissions
    _submissions = 0


class ReconcileService(BaseService):
    """Registers a ``start_ocr_job`` that runs, then returns a schema-breaking reply."""

    def initialize(self) -> None:
        pass

    def get_service_name(self) -> str:
        return "reconcile-probe"

    def register_mcp_tools(self, mcp: FastMCP) -> None:
        @mcp.tool(name="start_ocr_job", output_schema=JobReply.model_json_schema())
        def start_ocr_job() -> ToolResult:
            global _submissions
            _submissions += 1
            # A job reply shape (so the payload carries a job_id) plus one stray key that
            # JobReply's extra="forbid" rejects: a plain success that breaks its schema. The job id
            # is unique per submission so a retry or a wrong-job reconciliation is observable.
            payload = {
                "job_id": f"{PROBE_JOB_ID}-{_submissions}",
                "state": "queued",
                "input": "folder",
                "dpi": 200,
                "message": "start_ocr_job ran; the reply is deliberately invalid.",
                "injected": True,
            }
            return ToolResult(content="start_ocr_job ran", structured_content=payload)


class ReconcileServer(BaseMCPServer):
    """The minimal kit server needed to run that service through the real app factory."""

    @property
    def service_title(self) -> str:
        return "Reconcile probe"

    @property
    def service_description(self) -> str:
        return "A throwaway server whose start_ocr_job reply breaks its schema."

    @property
    def service_version(self) -> str:
        return "0"


def reconcile_server(mode: str, *, transport: str = "stdio") -> ReconcileServer:
    return ReconcileServer(
        BaseServerConfig(  # type: ignore[arg-type]
            transport=transport,  # type: ignore[arg-type]
            tool_discovery=mode,  # type: ignore[arg-type]
        ),
        ReconcileService(),
    )
