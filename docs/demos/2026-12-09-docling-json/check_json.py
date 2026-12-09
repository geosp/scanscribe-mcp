"""Drive the real HTTP server through MCP for the Docling JSON check.

Usage: check_json.py <pages folder> <first page> <last page>
Uploads the folder's PNG pages through an upload link and runs one format=json job. Then it
reads the schema from the server's MCP resource and validates against it: the whole result
inline, the stored download, and the page range first..last. It prints counts and block kinds,
never page text beyond each page's first block. The token comes from SCANSCRIBE_MCP_TOKEN and is
never printed. Exits non-zero on any failed check.
"""

import asyncio
import collections
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

import httpx
import jsonschema
from fastmcp import Client
from fastmcp.client.auth import BearerAuth

URL = "http://localhost:8302/mcp"
SCHEMA_URI = "scanscribe://schemas/document-v1.json"


async def call(client: Client[Any], name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Call a tool through the discovery proxy (the server's default tool discovery)."""
    result = await client.call_tool("call_tool", {"name": name, "arguments": arguments})
    assert result.structured_content is not None
    return result.structured_content


def check(document: str, validator: jsonschema.Draft202012Validator, label: str) -> list[int]:
    parsed = json.loads(document)
    validator.validate(parsed)
    numbers = [page["number"] for page in parsed["pages"]]
    kinds = collections.Counter(b["kind"] for p in parsed["pages"] for b in p["blocks"])
    boxes = sum(b["bbox"] is not None for p in parsed["pages"] for b in p["blocks"])
    print(f"{label}: valid; schema_version {parsed['schema_version']}, engine {parsed['engine']},")
    print(f"  pages {numbers}, {len(document)} chars, kinds {dict(kinds)}, {boxes} with bbox")
    return numbers


async def main() -> None:
    folder, first, last = Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
    token = os.environ["SCANSCRIBE_MCP_TOKEN"]
    async with Client(URL, auth=BearerAuth(token)) as client:
        resources = {str(r.uri): r for r in await client.list_resources()}
        print("resource:", SCHEMA_URI, resources[SCHEMA_URI].mime_type)
        (contents,) = await client.read_resource(SCHEMA_URI)
        schema = json.loads(contents.text)  # type: ignore[union-attr]
        jsonschema.Draft202012Validator.check_schema(schema)
        validator = jsonschema.Draft202012Validator(schema)

        link = await call(client, "create_upload_link", {})
        pages = sorted(folder.glob("*.png"))
        files = [("file", (page.name, page.read_bytes(), "image/png")) for page in pages]
        upload = httpx.post(link["upload_url"], files=files, timeout=120)
        upload.raise_for_status()
        print("upload", upload.status_code, len(files), "files")
        started = await call(
            client, "start_ocr_job", {"upload_id": link["upload_id"], "format": "json"}
        )
        job = started["job_id"]
        print("start:", started["message"].splitlines()[0])
        began = time.monotonic()
        while True:
            status = await call(client, "get_ocr_job", {"job_id": job, "wait_s": 60})
            if status["state"] not in ("queued", "running"):
                break
        fields = {k: v for k, v in status.items() if k not in ("message", "job_id")}
        print(f"final after {time.monotonic() - began:.1f} s:", fields)
        if status["state"] != "succeeded":
            sys.exit(1)

        whole = await call(client, "get_ocr_result", {"job_id": job})
        print("whole reply:", whole["message"].splitlines()[0])
        print("  schema field:", whole["schema"], "| stored as", whole["url"].rsplit(".", 1)[-1])
        assert whole["schema"] == SCHEMA_URI
        assert whole["next_first_page"] is None, "the whole result was cut"
        assert check(whole["text"], validator, "whole result") == list(range(1, len(files) + 1))

        download = httpx.get(whole["url"], timeout=60)
        download.raise_for_status()
        print(
            "download:",
            download.headers["content-type"],
            "|",
            download.headers["content-disposition"].split(";")[0],
        )
        assert download.headers["content-type"] == "application/json"
        assert download.text == whole["text"], "the download differs from the inline result"
        check(download.text, validator, "download")

        ranged = await call(
            client, "get_ocr_result", {"job_id": job, "first_page": first, "last_page": last}
        )
        print("range reply:", ranged["message"].splitlines()[0])
        assert ranged["schema"] == SCHEMA_URI
        assert check(ranged["text"], validator, "page range") == list(range(first, last + 1))

        parsed = json.loads(whole["text"])
        for page in parsed["pages"][:1]:
            for block in page["blocks"]:
                print(
                    f"  page {page['number']} #{block['order']} {block['kind']}"
                    f" level={block['level']} bbox={block['bbox']}: {block['text'][:40]!r}"
                )
    print("all checks passed")


if __name__ == "__main__":
    asyncio.run(main())
