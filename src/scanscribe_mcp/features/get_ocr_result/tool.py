"""MCP tool: get_ocr_result (R2, R13, R14)."""

from __future__ import annotations

from typing import Annotated

from fastmcp import FastMCP
from fastmcp.tools import ToolResult
from pydantic import Field

from ...errors import InvalidArgumentsError
from ...jobs import Job
from ...models import OcrResultReply
from ...ocr_service import SCHEMA_URI, OcrService
from ...results import finish, flagged_lines, flagged_pages, reply, tool_errors

RANGES = """\
The whole text comes back inline when it is short enough; otherwise ask for page ranges with \
first_page and last_page. On the HTTP server the reply also has a download URL for the whole \
text; on a local server, output_path saves it to a file. A range that is too long comes back cut \
at a page boundary, and the reply names the next first_page."""

DESCRIPTIONS = {
    "paddle": "Get a succeeded job's page-marked text\n\nEach page starts with a "
    "`--- Page N ---` line. " + RANGES,
    "docling": "Get a succeeded job's text, Markdown or JSON\n\nIn text each page starts with "
    "a `--- Page N ---` line, in Markdown with `<!-- page N -->`. " + RANGES + " JSON always "
    "comes back as one document, {schema_version, engine, model_revision, pages}, holding the "
    "pages returned: a whole result too long to fit is cut after the last page that fits, and "
    "the reply names the next first_page. Its schema is the MCP resource named in the reply's "
    "schema field, scanscribe://schemas/document-v1.json. truncated_pages lists pages cut off "
    "at the model's output limit, unreadable_pages pages left empty.",
}


def schema_fields(job: Job) -> tuple[dict[str, str], list[str]]:
    """On a JSON job, the `schema` field and the line naming it, for every reply (JSON plan D4,
    R11); nothing otherwise."""
    if job.options.format != "json":
        return {}, []
    return {"schema": SCHEMA_URI}, [
        f"The JSON follows the schema in the MCP resource {SCHEMA_URI}."
    ]


def register_tool(mcp: FastMCP, ocr: OcrService) -> None:
    @mcp.tool(
        description=DESCRIPTIONS[ocr.engine],
        output_schema=OcrResultReply.model_json_schema(),
    )
    async def get_ocr_result(
        job_id: Annotated[str, Field(description="The job_id of a succeeded job")],
        first_page: Annotated[
            int | None, Field(description="Return only pages from this one (1-based)")
        ] = None,
        last_page: Annotated[
            int | None, Field(description="Return only pages up to this one (inclusive)")
        ] = None,
        output_path: Annotated[
            str | None,
            Field(
                description="Absolute path of a file on this machine to write the whole text "
                "to, replacing any file there (local stdio server only)"
            ),
        ] = None,
    ) -> ToolResult:
        def compute() -> ToolResult:
            if output_path is not None:
                ocr.check_local_paths("output_path")
                if first_page is not None or last_page is not None:
                    raise InvalidArgumentsError(
                        "output_path writes the whole text; leave out first_page and last_page"
                    )
                path, chars = ocr.write_result(job_id, output_path)
                total = len(ocr.page_blocks(job_id))
                job = ocr.get_job(job_id)
                flagged = flagged_pages(job)
                schema_field, schema = schema_fields(job)
                m = OcrResultReply(job_id=job_id, pages=total, message="")
                m.output_path = str(path)
                m.chars = chars
                if "schema" in schema_field:
                    m.schema_resource = schema_field["schema"]
                if flagged:
                    m.truncated_pages = flagged["truncated_pages"]
                    m.unreadable_pages = flagged["unreadable_pages"]
                head = f"Wrote {total} pages ({chars} characters) to {path}."
                m.message = "\n".join([head, *schema, *flagged_lines(m)])
                return reply(m)
            result = ocr.result(job_id, first_page, last_page)
            document = ocr.result_document(job_id)
            job = ocr.get_job(job_id)
            flagged = flagged_pages(job)
            limit = ocr.config.max_inline_chars
            schema_field, schema = schema_fields(job)
            m = OcrResultReply(job_id=job_id, pages=result.total_pages, message="")
            m.first_page = result.first_page
            m.last_page = result.last_page
            m.next_first_page = result.next_first_page
            m.inline = result.text is not None
            # The text itself, for clients that show the model only structured content.
            m.text = result.text
            if "schema" in schema_field:
                m.schema_resource = schema_field["schema"]
            if flagged:
                m.truncated_pages = flagged["truncated_pages"]
                m.unreadable_pages = flagged["unreadable_pages"]
            ways = ["ask for page ranges with first_page and last_page"]
            download: list[str] = []
            if document is not None:
                m.document = document.id
                m.url = document.url
                download = [f"Download the whole text: {document.url} (document id {document.id})."]
                ways.insert(0, "download it from the URL above")
            if ocr.local_paths:
                ways.append("pass output_path to write the whole text to a local file")
            if first_page is None and last_page is None:
                m.chars = result.chars
                if result.text is not None and result.next_first_page is not None:
                    # A whole JSON result over the limit comes back cut, as one document (D3, R6).
                    lines = [
                        f"Job {job_id}: pages {result.first_page} to {result.last_page} of "
                        f"{result.total_pages} ({result.chars} characters in all).",
                        *download,
                        f"The result was cut at the {limit}-character inline limit; continue with "
                        f"first_page={result.next_first_page}.",
                        *schema,
                    ]
                    m.message = "\n".join([*lines, *flagged_lines(m)])
                    return reply(m, result.text)
                if result.text is not None:
                    lines = [
                        f"Job {job_id}: {result.total_pages} pages, {result.chars} characters.",
                        *download,
                        *schema,
                    ]
                    m.message = "\n".join([*lines, *flagged_lines(m)])
                    return reply(m, result.text)
                lines = [
                    f"Job {job_id}: {result.total_pages} pages, {result.chars} characters, "
                    "more than "
                    f"the {limit}-character inline limit, so no text is returned here.",
                    *download,
                    "To get it, " + ", or ".join(ways) + ".",
                    *schema,
                    *flagged_lines(m),
                ]
                m.message = "\n".join(lines)
                return reply(m)
            if result.text is None:
                lines = [
                    f"Page {first_page or 1} alone is longer than the {limit}-character inline "
                    "limit, so no text is returned here.",
                    *download,
                ]
                if ocr.local_paths:
                    lines.append("Pass output_path to write the whole text to a local file.")
                m.message = "\n".join([*lines, *schema])
                return reply(m)
            lines = [
                f"Pages {result.first_page} to {result.last_page} of {result.total_pages}.",
                *download,
            ]
            if result.next_first_page is not None:
                lines.append(
                    f"The range was cut at the {limit}-character inline limit; continue with "
                    f"first_page={result.next_first_page}."
                )
            m.message = "\n".join([*lines, *schema, *flagged_lines(m)])
            return reply(m, result.text)

        with tool_errors("get_ocr_result") as call:
            call.result = compute()
        return finish(call, "get_ocr_result")
