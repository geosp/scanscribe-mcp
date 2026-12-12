"""MCP tool: start_ocr_job (R1-R4, R6)."""

from __future__ import annotations

from typing import Annotated

from fastmcp import FastMCP
from fastmcp.tools import ToolResult
from pydantic import Field

from ...models import JobReply
from ...ocr_service import OcrService
from ...results import finish, job_reply, reply, tool_errors

COMMON = """\
Start OCR of one input as a background job and return its job_id at once

Pass exactly one of input_path, upload_id or document. From an upload_id the job takes
that link's files: one PDF, one zip of page images, or page images, read in natural
name order (p2 before p10); the link then closes. Jobs run one at a time, in order.
Follow the job with get_ocr_job(job_id, wait_s=60), then fetch the text with
get_ocr_result(job_id)."""

DESCRIPTIONS = {
    "paddle": COMMON + " This server's Paddle engine writes only the text format.",
    "docling": COMMON + " This server's Docling engine reads whole pages, columns included: "
    "leave out lang and columns. Pass format=markdown for headings, lists and tables, or "
    "format=json for every block with its kind (heading, footnote, page_header, ...), reading "
    "order, table rows and bounding box; its schema is the MCP resource "
    "scanscribe://schemas/document-v1.json.",
}


def register_tool(mcp: FastMCP, ocr: OcrService) -> None:
    @mcp.tool(
        description=DESCRIPTIONS[ocr.engine],
        output_schema=JobReply.model_json_schema(),
    )
    async def start_ocr_job(
        input_path: Annotated[
            str | None,
            Field(
                description="Absolute path of a PDF or a folder of page images on this machine "
                "(local stdio server only)"
            ),
        ] = None,
        upload_id: Annotated[
            str | None, Field(description="The upload_id of an upload link (HTTP server only)")
        ] = None,
        document: Annotated[
            str | None,
            Field(description="The id of an uploaded PDF or zip document (HTTP server only)"),
        ] = None,
        lang: Annotated[
            str | None,
            Field(description="OCR language (Paddle only); default: the server's first language"),
        ] = None,
        dpi: Annotated[
            int | None, Field(description="Resolution for rendering PDF pages; default 200")
        ] = None,
        columns: Annotated[
            int | None,
            Field(
                description="Text columns per page, read left to right; default 1 (Paddle "
                "only: Docling reads columns itself)"
            ),
        ] = None,
        format: Annotated[
            str | None,
            Field(
                description="Result format: text (default), or markdown or json on a Docling server"
            ),
        ] = None,
    ) -> ToolResult:
        with tool_errors("start_ocr_job") as call:
            job = ocr.start_job(
                input_path=input_path,
                upload_id=upload_id,
                document=document,
                lang=lang,
                dpi=dpi,
                columns=columns,
                format=format,
            )
            fields = job_reply(job, ocr.clock())
            if job.input.page_count is not None:
                fields.page_images = job.input.page_count
            options = job.options
            if options.engine == "docling":
                described = f"Docling, dpi {fields.dpi}, format {fields.format}"
            else:
                described = f"lang {fields.lang}, dpi {fields.dpi}, columns {fields.columns}"
            lines = [f"Job {fields.job_id} is {fields.state} ({described})."]
            if job.input.files:
                fields.files = list(job.input.files)
                shown = ", ".join(job.input.files[:10])
                more = len(job.input.files) - 10
                lines.append(
                    f"It took {len(job.input.files)} uploaded file(s): {shown}"
                    + (f" and {more} more" if more > 0 else "")
                    + "."
                )
            lines.append(f"Follow it with get_ocr_job(job_id={fields.job_id!r}, wait_s=60).")
            fields.message = "\n".join(lines)
            call.result = reply(fields)
        return finish(call, "start_ocr_job")
