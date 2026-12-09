"""Drive the real HTTP server through MCP for the Docling GPU check.

Usage: check_client.py <pages folder> <text|markdown> [cancel]
Uploads the folder's PNG pages through an upload link, starts a job, optionally cancels it once
the first batch is being read, waits for the end, and prints the status fields and the result's
first and last lines. The token comes from SCANSCRIBE_MCP_TOKEN and is never printed.
"""

import asyncio
import os
import sys
import time
from pathlib import Path
from typing import Any

import httpx
from fastmcp import Client
from fastmcp.client.auth import BearerAuth

URL = "http://localhost:8302/mcp"


async def call(client: Client[Any], name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Call a tool through the discovery proxy (the server's default tool discovery)."""
    result = await client.call_tool("call_tool", {"name": name, "arguments": arguments})
    assert result.structured_content is not None
    return result.structured_content


async def main() -> None:
    folder, fmt = Path(sys.argv[1]), sys.argv[2]
    cancel = sys.argv[3:] == ["cancel"]
    token = os.environ["SCANSCRIBE_MCP_TOKEN"]
    async with Client(URL, auth=BearerAuth(token)) as client:
        link = await call(client, "create_upload_link", {})
        pages = sorted(folder.glob("*.png"))
        files = [("file", (page.name, page.read_bytes(), "image/png")) for page in pages]
        upload = httpx.post(link["upload_url"], files=files, timeout=120)
        upload.raise_for_status()
        print("upload", upload.status_code, len(files), "files")
        arguments = {"upload_id": link["upload_id"], "format": fmt}
        started = await call(client, "start_ocr_job", arguments)
        job = started["job_id"]
        print("start:", started["message"].splitlines()[0])
        began = time.monotonic()
        if cancel:
            while True:
                status = await call(client, "get_ocr_job", {"job_id": job, "wait_s": 1})
                if status.get("step") == "recognizing" and status.get("page", 0) >= 1:
                    break
            reply = await call(client, "cancel_ocr_job", {"job_id": job})
            print("cancel at page", status.get("page"), ":", reply["message"].splitlines()[0])
        while True:
            status = await call(client, "get_ocr_job", {"job_id": job, "wait_s": 60})
            if status["state"] not in ("queued", "running"):
                break
            progress = (status.get("step"), status.get("page"), status.get("total"))
            print("  ...", *progress, "on", status.get("device"))
        fields = {k: v for k, v in status.items() if k not in ("message", "job_id")}
        print(f"final after {time.monotonic() - began:.1f} s:", fields)
        if status["state"] != "succeeded":
            return
        result = await call(client, "get_ocr_result", {"job_id": job})
        suffix = result["url"].rsplit(".", 1)[-1]
        print("result:", result["pages"], "pages,", result.get("chars"), "chars, stored as", suffix)
        print("flags:", result.get("truncated_pages"), result.get("unreadable_pages"))
        lines = (result["text"] or "").splitlines()
        print("--- first lines ---", *lines[:12], sep="\n")
        print("--- last lines ---", *lines[-4:], sep="\n")


if __name__ == "__main__":
    asyncio.run(main())
