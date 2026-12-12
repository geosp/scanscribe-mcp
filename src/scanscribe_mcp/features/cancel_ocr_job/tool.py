"""MCP tool: cancel_ocr_job (R10)."""

from __future__ import annotations

from typing import Annotated

from fastmcp import FastMCP
from fastmcp.tools import ToolResult
from pydantic import Field

from ...jobs import JobState
from ...models import JobReply
from ...ocr_service import OcrService
from ...results import finish, job_reply, reply, tool_errors

DESCRIPTIONS = {
    "paddle": "Cancel a job: a queued job at once, a running job before its next page",
    "docling": "Cancel a job: a queued job at once, a running job after the batch of up to 4 "
    "pages being read",
}
DETAIL = (
    "\n\nA job that has already finished keeps its state. Check a running job with get_ocr_job "
    "until it reports cancelled."
)


def register_tool(mcp: FastMCP, ocr: OcrService) -> None:
    @mcp.tool(
        description=DESCRIPTIONS[ocr.engine] + DETAIL,
        output_schema=JobReply.model_json_schema(),
    )
    async def cancel_ocr_job(
        job_id: Annotated[str, Field(description="The job_id from start_ocr_job")],
    ) -> ToolResult:
        with tool_errors("cancel_ocr_job") as call:
            job, changed = ocr.cancel_job(job_id)
            fields = job_reply(job, ocr.clock())
            fields.cancel_requested = changed
            if job.state is JobState.CANCELLED and changed:
                line = f"Job {job.id} was cancelled before it started."
            elif job.state is JobState.RUNNING and ocr.engine == "docling":
                line = (
                    f"Job {job.id} will stop after the batch of pages being read, if more follow. "
                    "get_ocr_job shows whether it ends cancelled or, if the last batch was already "
                    "being read, succeeded."
                )
            elif job.state is JobState.RUNNING:
                line = (
                    f"Job {job.id} will stop at its next check: before its next page, if it has "
                    "one. get_ocr_job shows whether it ends cancelled or, if the last page was "
                    "already being read, succeeded."
                )
            else:
                line = f"Job {job.id} has already finished as {job.state}; nothing was cancelled."
            fields.message = line
            call.result = reply(fields)
        return finish(call, "cancel_ocr_job")
