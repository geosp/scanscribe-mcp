"""Drive this server's typed tools as a deterministic program, with no LLM and no prose parsing.

This is the client half of docs/tool-contracts.md and of issue #18 (R4): it reads only the JSON
fields of each tool's contract — name, outputSchema, structuredContent and isError — never a text
block, drives a whole OCR job, and branches on failures by code. The recipe is mcp-service-kit's
tested `examples/contract_client.py`: mode detection, exact-name search, schema fetch, a direct or
proxied call, and `jsonschema` validation of NON-error results only (an error result's payload is
the error envelope, never the success schema). A `start_ocr_job` rejected by the server's own
validator (`output_validation_failed`) is reconciled from the job id the failure already carries in
`error.details.structured_content` and is NOT retried blindly, because the job already ran.

Run it against a live server:

    # Streamable HTTP (the token comes from SCANSCRIBE_MCP_TOKEN and is never printed):
    SCANSCRIBE_MCP_TOKEN=... python check_client.py --transport http --url http://host:8302/mcp
    #    --engine docling --format json  also validates the document JSON and fetches its artifact

    # stdio, as a subprocess of a command that serves stdio on this machine. The discovery mode is a
    # property of the SERVER, so set it in the command (`--tool-discovery`), not just with `--mode`:
    python check_client.py --transport stdio --mode eager \
        --command "uv run scanscribe-mcp --tool-discovery eager" --pages ./pages

`--mode` is `eager` or `dynamic` and must match the server's own mode (a mismatch is reported, not
silently overridden); `detect` (default) reads the mode from the server.
`--pages` is a folder of generated page images (see make_pages.py) for a stdio job.
Exits non-zero if any reply breaks its advertised schema or a job does not succeed.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shlex
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
import jsonschema
from fastmcp import Client
from fastmcp.client.auth import BearerAuth
from fastmcp.client.transports import StdioTransport, StreamableHttpTransport
from mcp.types import TextResourceContents

SEARCH_TOOL_NAME = "search_tools"
CALL_TOOL_NAME = "call_tool"
SCHEMA_URI = "scanscribe://schemas/document-v1.json"


class ContractError(RuntimeError):
    """A tool call came back as an error result.

    `code` is `structuredContent.error.code` when the server sent one (the kit's own failure is
    `output_validation_failed`), and None for FastMCP's text-only failures — an unknown tool, bad
    arguments, a raised exception. `details` is `structuredContent.error.details` when present; for
    `output_validation_failed` it carries the payload the tool returned, which the client reconciles
    instead of retrying. Branch on the code, never on the text: the text differs between modes.
    """

    def __init__(
        self, message: str, code: str | None = None, details: dict[str, Any] | None = None
    ) -> None:
        super().__init__(message)
        self.code = code
        self.details = details


class Contract:
    """A connected client, its discovery mode, and a cache of each tool's advertised schema."""

    def __init__(self, client: Client[Any]) -> None:
        self.client = client
        self.dynamic: bool | None = None
        self._schemas: dict[str, dict[str, Any] | None] = {}

    async def detect_mode(self) -> bool:
        """Whether the server is dynamic, keyed on the reserved `search_tools` name (the recipe)."""
        if self.dynamic is None:
            listed = {tool.name for tool in await self.client.list_tools()}
            self.dynamic = SEARCH_TOOL_NAME in listed
        return self.dynamic

    async def output_schema(self, name: str) -> dict[str, Any] | None:
        """The tool's advertised `outputSchema`, from wherever its mode advertises it.

        Eager reads it from `tools/list`; dynamic from `search_tools`, found by exact name (the kit
        returns an exactly named tool first). Cached per name.
        """
        if name in self._schemas:
            return self._schemas[name]
        dynamic = await self.detect_mode()
        if not dynamic:
            entry = {tool.name: tool for tool in await self.client.list_tools()}.get(name)
            if entry is None:
                raise LookupError(f"tools/list has no tool named {name!r}")
            schema: dict[str, Any] | None = entry.output_schema
        else:
            search = await self.client.call_tool_mcp(SEARCH_TOOL_NAME, {"query": name})
            if search.is_error:
                _raise_call(f"search_tools failed for {name!r}", search)
            entries = (search.structured_content or {}).get("result")
            if not isinstance(entries, list):
                raise ContractError(f"search_tools for {name!r} returned no result list")
            found = next(
                (e for e in entries if isinstance(e, dict) and e.get("name") == name), None
            )
            if found is None:
                raise LookupError(f"search found no tool named {name!r}")
            schema = found.get("outputSchema")
        self._schemas[name] = schema
        return schema

    async def _dispatch(self, name: str, arguments: dict[str, Any]) -> Any:
        """Send `tools/call` through the mode's path: direct in eager, proxied in dynamic.

        The single place the client talks to a tool; `call` and `start_job` share it so the mode
        branch and the direct/proxied envelope can never drift between the success and reconcile
        paths.
        """
        if await self.detect_mode():
            return await self.client.call_tool_mcp(
                CALL_TOOL_NAME, {"name": name, "arguments": arguments}
            )
        return await self.client.call_tool_mcp(name, arguments)

    async def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Call a tool the way its mode exposes it and return its validated `structuredContent`.

        A failure is raised as `ContractError` (branch on `.code`), never by parsing text. A success
        is validated against the advertised `outputSchema`, so a reply that breaks the contract
        fails here rather than reaching the caller.
        """
        schema = await self.output_schema(name)
        result = await self._dispatch(name, arguments)
        if result.is_error:
            _raise_call(f"tool {name!r} failed", result)
        if schema is not None:
            jsonschema.validate(result.structured_content, schema)
        return result.structured_content or {}

    async def start_job(self, arguments: dict[str, Any]) -> str:
        """Start a job and return its id, reconciling a validation failure instead of retrying.

        `start_ocr_job` creates the job before it builds its reply; if that reply breaks the tool's
        own `outputSchema`, the server replaces it with `output_validation_failed` whose
        `error.details.structured_content` is the reply the tool returned — including the `job_id`.
        The job has already run, so this recovers that id and keeps following the job; it never
        submits again (R4, D5). Any other failure is raised unchanged.
        """
        name = "start_ocr_job"
        schema = await self.output_schema(name)
        result = await self._dispatch(name, arguments)
        if result.is_error:
            error = (result.structured_content or {}).get("error")
            code = error.get("code") if isinstance(error, dict) else None
            details = error.get("details") if isinstance(error, dict) else None
            if code == "output_validation_failed" and isinstance(details, dict):
                job_id = _recovered_job_id(details)
                if job_id is not None:
                    print(
                        "  start_ocr_job's reply broke its schema (the job still ran); "
                        f"reconciled job {job_id} from error.details, no retry"
                    )
                    return job_id
            _raise_call("tool 'start_ocr_job' failed", result)
        if schema is not None:
            jsonschema.validate(result.structured_content, schema)
        job_id = (result.structured_content or {}).get("job_id")
        if not isinstance(job_id, str):
            raise ContractError("start_ocr_job succeeded with no job_id")
        return job_id


def _recovered_job_id(details: dict[str, Any]) -> str | None:
    """The job id carried in an `output_validation_failed` payload, if any (D5's exact key)."""
    payload = details.get("structured_content")
    if isinstance(payload, dict):
        job_id = payload.get("job_id")
        if isinstance(job_id, str):
            return job_id
    return None


def _raise_call(prefix: str, result: Any) -> None:
    """Raise the error result as a ContractError carrying its error code and details."""
    error = (result.structured_content or {}).get("error")
    code = error.get("code") if isinstance(error, dict) else None
    details = error.get("details") if isinstance(error, dict) else None
    raise ContractError(f"{prefix}: code={code}", code, details)


async def _await_job(client: Contract, job_id: str, *, max_waits: int = 60) -> dict[str, Any]:
    """Follow a job to a final state, validating every status reply against its schema."""
    for _ in range(max_waits):
        status = await client.call("get_ocr_job", {"job_id": job_id, "wait_s": 30})
        if status.get("state") not in ("queued", "running"):
            return status
    raise ContractError(f"job {job_id} never finished")


async def _validate_document(schema_text: str, document: str, label: str) -> None:
    """Check a document JSON against the served schema, without interpreting its text."""
    schema = json.loads(schema_text)
    jsonschema.Draft202012Validator.check_schema(schema)
    jsonschema.Draft202012Validator(schema).validate(json.loads(document))
    print(f"  {label}: valid document JSON")


async def drive_job(
    client: Contract,
    *,
    pages: Path,
    fmt: str,
    engine: str,
    http: Any = None,
) -> dict[str, Any]:
    """Run one whole OCR job through the recipe and validate every non-error reply.

    On stdio the input is a local `pages` folder; on HTTP the pages are uploaded through a short-
    lived link first (the upload link is itself the credential; the /mcp bearer never rides along),
    using a plain `http` client whose base URL is the origin the client reached /mcp on. Returns the
    `get_ocr_result` reply. Raises on any schema break or a job that does not succeed.
    """
    files = sorted(pages.glob("*.png"))
    if not files:
        raise ContractError(f"no page images in {pages}")
    arguments: dict[str, Any] = {}
    if http is not None:
        link = await client.call("create_upload_link", {"max_files": max(10, len(files))})
        # Upload to the advertised link URL (its path is the credential); only the download is
        # re-anchored to the client origin. No bearer rides on either (the plain client sends none).
        posted = http.post(
            link["upload_url"],
            files=[("file", (f.name, f.read_bytes(), "image/png")) for f in files],
            timeout=120,
        )
        posted.raise_for_status()
        print(f"  uploaded {len(files)} file(s) through the link: HTTP {posted.status_code}")
        arguments["upload_id"] = link["upload_id"]
    else:
        arguments["input_path"] = str(pages)
    if engine == "docling":
        arguments["format"] = fmt
    elif fmt != "text":
        print(f"  note: --format {fmt} is only meaningful on a Docling server; ignored for Paddle")

    job_id = await client.start_job(arguments)
    print(f"  job {job_id} started")
    began = time.monotonic()
    status = await _await_job(client, job_id)
    print(
        f"  job {job_id} finished {status['state']} after "
        f"{time.monotonic() - began:.1f}s (schema-valid status reply)"
    )
    if status["state"] != "succeeded":
        raise ContractError(f"job ended {status['state']}: {status.get('error')}")

    result = await client.call("get_ocr_result", {"job_id": job_id})
    print(f"  result: {result['pages']} page(s), inline={result.get('inline')}")
    if engine == "docling" and fmt == "json":
        if result.get("schema") != SCHEMA_URI:
            raise ContractError(
                f"json result names schema {result.get('schema')!r}, not {SCHEMA_URI}"
            )
        (contents,) = await client.client.read_resource(SCHEMA_URI)
        if not isinstance(contents, TextResourceContents):
            raise ContractError("the document schema resource was not served as text")
        schema_text = contents.text
        validated = 0
        if result.get("text") is not None:
            await _validate_document(schema_text, result["text"], "inline")
            validated += 1
        if http is not None and result.get("url"):
            # Fetch from the origin the client is connected to, using only the artifact URL's path,
            # so a request is never sent to a host the server merely advertises (its base_url can
            # differ from where the client reached /mcp).
            path = urlsplit(result["url"]).path
            download = http.get(path, timeout=60)
            download.raise_for_status()
            await _validate_document(schema_text, download.text, "artifact")
            validated += 1
        if validated == 0:
            raise ContractError("a json job returned neither inline text nor an artifact URL")
    return result


def _make_http(url: str) -> httpx.Client:
    """A plain httpx client for uploads and downloads, with no bearer token.

    Uploads carry the upload link's own credential in its URL and downloads carry the download URL
    (each is itself the shared secret), so the /mcp bearer token never rides along. The base URL is
    the origin the caller connected to, so a download stays on that origin and never goes to a host
    the server only advertises in `base_url`.
    """
    split = urlsplit(url)
    base = f"{split.scheme}://{split.netloc}"
    return httpx.Client(base_url=base, timeout=120)


async def _run(args: argparse.Namespace) -> int:
    http = None
    if args.transport == "http":
        client: Client[Any] = Client(
            StreamableHttpTransport(args.url), auth=BearerAuth(os.environ["SCANSCRIBE_MCP_TOKEN"])
        )
        http = _make_http(args.url)
    else:
        command = args.command or "uv run scanscribe-mcp"
        parts = shlex.split(command)
        client = Client(StdioTransport(parts[0], parts[1:], env=dict(os.environ), keep_alive=False))

    async with client:
        contract = Contract(client)
        real_dynamic = SEARCH_TOOL_NAME in {tool.name for tool in await client.list_tools()}
        real_mode = "dynamic" if real_dynamic else "eager"
        forced = args.mode != "detect"
        if forced and args.mode != real_mode:
            print(
                f"contract check failed: --mode {args.mode} but the server runs {real_mode}; set "
                "the mode on the server (--command/--tool-discovery or --url), not the client",
                file=sys.stderr,
            )
            return 1
        contract.dynamic = real_dynamic
        forced_label = "forced" if forced else "detected"
        print(f"mode: {real_mode} ({forced_label}), transport: {args.transport}")
        pages = Path(args.pages)
        try:
            await drive_job(
                contract,
                pages=pages,
                fmt=args.format,
                engine=args.engine,
                http=http,
            )
        except (ContractError, LookupError) as exc:
            print(f"contract check failed: {exc}", file=sys.stderr)
            code = getattr(exc, "code", None)
            if code:
                print(f"  branchable code: {code}", file=sys.stderr)
            return 1
        except jsonschema.ValidationError as exc:
            print(f"a reply broke its advertised schema: {exc.message}", file=sys.stderr)
            return 1
        except (httpx.HTTPError, OSError) as exc:
            print(f"a transport or HTTP error (not a contract failure): {exc}", file=sys.stderr)
            return 1
    print("all contract checks passed")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Discover, call and validate this server's typed tools without an LLM."
    )
    parser.add_argument("--mode", choices=["detect", "eager", "dynamic"], default="detect")
    parser.add_argument("--transport", choices=["http", "stdio"], default="http")
    parser.add_argument("--url", default="http://localhost:8302/mcp", help="HTTP /mcp endpoint")
    parser.add_argument("--command", default=None, help="stdio server command (stdio transport)")
    parser.add_argument("--pages", required=True, help="folder of generated page images")
    parser.add_argument("--engine", choices=["paddle", "docling"], default="paddle")
    parser.add_argument("--format", choices=["text", "markdown", "json"], default="text")
    args = parser.parse_args(argv)
    return asyncio.run(_run(args))


if __name__ == "__main__":
    sys.exit(main())
