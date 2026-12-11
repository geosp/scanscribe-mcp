"""Branchable caller-facing failures, each carrying a stable code (D4).

The service stays MCP-free (ADR-0004): these are ``ValueError`` subclasses (a caller's mistake)
that hold a stable ``code`` string and optional caller-safe ``details`` (ids, limits — never server
paths, R22). The one mapper in ``results.py`` turns them into an error ``ToolResult`` with the
envelope; no tool grows its own handler. Codes are added, never removed, and none is text-parsed.
"""

from __future__ import annotations

from typing import Any


class ToolProblem(ValueError):
    """A caller-facing failure that maps to a stable ``code``."""

    code: str = "invalid_arguments"

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.details = details


class UnknownJobError(ToolProblem):
    """No job has this id, or it was purged."""

    code = "unknown_job"


class UnknownUploadError(ToolProblem):
    """An upload_id or document id is unknown or expired."""

    code = "unknown_upload"


class QueueFullError(ToolProblem):
    """The queue already holds its limit of queued jobs (R6)."""

    code = "queue_full"


class ServiceStuckError(ToolProblem):
    """A page hung; no new job may start until the server restarts (R28)."""

    code = "service_stuck"


class JobNotReadyError(ToolProblem):
    """``get_ocr_result`` was called on a job that has not succeeded."""

    code = "job_not_ready"


class NeedsHttpError(ToolProblem):
    """An upload-link or path feature was used on a server that does not offer it."""

    code = "needs_http"


class LocalPathsDisabledError(ToolProblem):
    """A path parameter was given where the server forbids local paths."""

    code = "local_paths_disabled"


class UploadLinkBusyError(ToolProblem):
    """Files are still arriving through the link a job would start from."""

    code = "upload_link_busy"


class UploadLinkOpenError(ToolProblem):
    """No file has arrived yet and the link still accepts uploads."""

    code = "upload_link_open"


class OpenLinksExceededError(ToolProblem):
    """The server already holds its limit of open upload links; wait for some to expire."""

    code = "open_links_exceeded"


class InvalidArgumentsError(ToolProblem):
    """A disallowed combination or out-of-range value."""

    code = "invalid_arguments"


class EngineOptionError(ToolProblem):
    """An option the server's engine rejects (e.g. ``lang`` on a Docling server)."""

    code = "engine_option"
