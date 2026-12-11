"""Shared helpers for the tools: error mapping and typed job replies.

Every successful reply is built through one of the ``models.py`` reply models: a builder passes
exactly the fields its branch sets, derives the human summary from that same instance, sets
``message`` on it, and hands it to ``reply``, which dumps ``exclude_unset`` (present nulls stay
present, absent keys stay absent) and mirrors the summary into the structured content.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, Protocol

from fastmcp.exceptions import ToolError
from fastmcp.tools import ToolResult
from mcp_types import TextContent

from .jobs import Job, JobState
from .models import JobReply

logger = logging.getLogger(__name__)


class _Flagged(Protocol):
    """A reply model carrying a Docling job's flagged-page lists."""

    truncated_pages: list[int] | None
    unreadable_pages: list[int] | None


@contextmanager
def tool_errors(tool: str) -> Iterator[None]:
    """Report a caller's mistake to the client as a tool error.

    The service raises ValueError only with messages meant for the caller, which never hold
    server paths (D11). Any other exception becomes "<tool> failed (<class>)" and is logged by
    class only: its text, or a traceback fastmcp would log, may hold a path (R22).
    """
    try:
        yield
    except ToolError:
        raise
    except ValueError as exc:
        raise ToolError(str(exc)) from exc
    except Exception as exc:
        logger.warning("tool %s failed (%s)", tool, type(exc).__name__)
        raise ToolError(f"{tool} failed ({type(exc).__name__})") from None


def job_fields(job: Job, now: float) -> dict[str, Any]:
    """The structured status of a job (R8), as the fields its state carries.

    These are exactly the keys the current code sets; the caller hands them to ``JobReply`` so the
    model is the single producer of the job status.
    """
    fields: dict[str, Any] = {
        "job_id": job.id,
        "state": job.state.value,
        "input": job.input.kind,
    }
    if job.options.engine == "docling":
        # Docling takes no language and reads columns itself (Docling plan D5).
        fields.update(engine="docling", format=job.options.format, dpi=job.options.dpi)
    else:
        fields.update(lang=job.options.lang, dpi=job.options.dpi, columns=job.options.columns)
    fields.update(flagged_pages(job))
    if job.state is JobState.RUNNING and job.step is not None:
        fields["step"] = job.step.value
    if job.page is not None:
        fields["page"] = job.page
    if job.total is not None:
        fields["total"] = job.total
    if job.state is JobState.RUNNING and job.page is not None and job.page_started is not None:
        fields["page_seconds"] = round(now - job.page_started, 1)
    if job.device is not None:
        fields["device"] = job.device
    if job.error is not None:
        fields["error"] = job.error
    if job.state is JobState.QUEUED:
        fields["queued_seconds"] = round(now - job.created, 1)
    if job.started is not None:
        end = job.finished if job.finished is not None else now
        fields["run_seconds"] = round(end - job.started, 1)
    return fields


def job_reply(job: Job, now: float) -> JobReply:
    """A job's status as a ``JobReply`` with an empty summary; the tool fills in ``message``."""
    return JobReply(**job_fields(job, now), message="")


def flagged_pages(job: Job) -> dict[str, list[int]]:
    """A Docling job's pages cut off at the token cap or left unreadable (Docling plan D6)."""
    if job.options.engine != "docling" or job.state is not JobState.SUCCEEDED:
        return {}
    return {
        "truncated_pages": list(job.truncated_pages),
        "unreadable_pages": list(job.unreadable_pages),
    }


def flagged_lines(reply: _Flagged) -> list[str]:
    """One line per kind of flagged page, for a reply's text."""
    lines = []
    if reply.truncated_pages:
        pages = ", ".join(map(str, reply.truncated_pages))
        lines.append(
            f"Pages cut off at the model's output limit (text may be incomplete): {pages}."
        )
    if reply.unreadable_pages:
        pages = ", ".join(map(str, reply.unreadable_pages))
        lines.append(f"Pages the model's output couldn't be read for (left empty): {pages}.")
    return lines


def job_summary(reply: JobReply) -> str:
    """One line a person can read, from a ``JobReply``."""
    parts = [f"Job {reply.job_id}: {reply.state}"]
    if reply.step is not None:
        parts.append(str(reply.step))
    if reply.page is not None and reply.total is not None:
        parts.append(f"page {reply.page} of {reply.total}")
    elif reply.total is not None:
        parts.append(f"{reply.total} pages")
    if reply.page_seconds is not None:
        parts.append(f"{reply.page_seconds} s on this page")
    if reply.device is not None:
        parts.append(f"on {reply.device}")
    line = ", ".join(parts)
    if reply.error is not None:
        line += f". Error: {reply.error}"
    return "\n".join([line, *flagged_lines(reply)])


def reply(reply_model: Any, *texts: str) -> ToolResult:
    """A summary text block, then any further text blocks, plus the model's structured content.

    Some clients (Claude Code among them) give the model only the structured content when there is
    one, so the summary goes into it as ``message`` too; a tool whose text blocks matter passes
    them in as further blocks, exactly as the raw OCR text is passed today.
    """
    structured = reply_model.model_dump(mode="json", exclude_unset=True, by_alias=True)
    message = structured["message"]
    content = [TextContent(type="text", text=message)]
    content += [TextContent(type="text", text=text) for text in texts]
    return ToolResult(content=content, structured_content=structured)
