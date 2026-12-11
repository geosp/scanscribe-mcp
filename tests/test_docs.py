"""Documentation drift guards: settings are documented, and the contract tables are generated.

Two independent checks. First, every ``ScanscribeMcpConfig`` setting is in the README table and the
decision log (task 02/5.1). Second, the reply-field tables in `docs/tool-contracts.md` are generated
from `model_json_schema()` (D6, task 2.1): each is wrapped in a marker pair, and the test
regenerates the block and fails on any drift — a renamed or retyped field, a changed description,
or a hand-edit to the table all break it. Nothing in the tables is hand-typed.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

from scanscribe_mcp import errors, models
from scanscribe_mcp.config import ScanscribeMcpConfig

ROOT = Path(__file__).resolve().parent.parent
FIELDS = sorted(ScanscribeMcpConfig.model_fields)
CONTRACTS = ROOT / "docs" / "tool-contracts.md"

# The reply models whose field tables appear, in order, on the contracts page.
TABLE_MODELS = {
    "JobReply": models.JobReply,
    "OcrResultReply": models.OcrResultReply,
    "UploadStatusReply": models.UploadStatusReply,
    "UploadLinkReply": models.UploadLinkReply,
    "UploadedFile": models.UploadedFile,
}


def _type_label(prop: dict[str, Any]) -> str:
    """A compact, stable type name for one JSON-Schema property."""
    if "$ref" in prop:
        return prop["$ref"].rsplit("/", 1)[-1]
    if prop.get("type") == "array":
        return f"array of {_type_label(prop['items'])}"
    if "enum" in prop:
        return "enum(" + ", ".join(map(str, prop["enum"])) + ")"
    if "const" in prop:
        return f"const({prop['const']})"
    if "anyOf" in prop:
        parts: list[str] = []
        for part in prop["anyOf"]:
            if part.get("type") == "null":
                continue
            label = _type_label(part)
            if label not in parts:
                parts.append(label)
        nullable = any(part.get("type") == "null" for part in prop["anyOf"])
        if nullable:
            parts.append("null")
        return " | ".join(parts)
    return prop.get("type", "object")


def reply_table(model: Any) -> list[str]:
    """The generated markdown field table for one reply model, from its JSON schema."""
    schema = model.model_json_schema()
    required = set(schema.get("required", []))
    lines = ["| Field | Type | Required | Description |", "| --- | --- | --- | --- |"]
    for name, prop in schema["properties"].items():
        kind = _type_label(prop).replace("|", "\\|")
        needed = "yes" if name in required else "no"
        description = prop.get("description", "").replace("|", "\\|")
        lines.append(f"| `{name}` | `{kind}` | {needed} | {description} |")
    return lines


def _region(text: str, marker: str) -> list[str]:
    """The lines between the start and end markers for a generated block, exclusive."""
    pattern = (
        r"<!-- generated:" + re.escape(marker) + r":start -->\n"
        r"(.*?)"
        r"<!-- generated:" + re.escape(marker) + r":end -->"
    )
    match = re.search(pattern, text, flags=re.S)
    assert match, f"docs/tool-contracts.md is missing the generated block for {marker!r}"
    return match.group(1).rstrip("\n").split("\n")


@pytest.mark.parametrize("field", FIELDS)
def test_setting_is_documented(field: str) -> None:
    name = f"SCANSCRIBE_MCP_{field.upper()}"
    readme_rows = [
        line for line in (ROOT / "README.md").read_text().splitlines() if line.startswith("| `")
    ]
    assert any(f"`{name}`" in row for row in readme_rows), f"{name} is not in the README table"
    log = (ROOT / "docs" / "decision-log.md").read_text()
    assert f"`{name}`" in log or f"`_{field.upper()}`" in log, f"{name} is not in the log"


@pytest.mark.parametrize(("marker", "model"), list(TABLE_MODELS.items()), ids=list(TABLE_MODELS))
def test_the_reply_table_is_generated_from_the_model(marker: str, model: Any) -> None:
    """The page's field table for a reply model equals what model_json_schema() yields now."""
    expected = reply_table(model)
    actual = _region(CONTRACTS.read_text(), marker)
    assert actual == expected, (
        f"the {marker} table drifted from model_json_schema(); regenerate it from the model"
    )


def test_the_error_code_table_lists_exactly_the_documented_codes() -> None:
    """The code table in the page names exactly the codes the error taxonomy defines."""
    text = CONTRACTS.read_text()
    table = _region(text, "error-codes")
    codes = {
        line.split("|")[1].strip().strip("`")
        for line in table[2:]  # skip the header and the separator row
        if line.startswith("|")
    }
    defined = {
        value.code
        for value in vars(errors).values()
        if isinstance(value, type) and issubclass(value, errors.ToolProblem)
    }
    assert codes == defined, f"the page's code set drifted: {codes ^ defined}"


def test_the_contracts_page_links_the_served_document_schema() -> None:
    """R7: the page names the served document-JSON resource the replies point at."""
    assert "scanscribe://schemas/document-v1.json" in CONTRACTS.read_text()


@pytest.mark.parametrize("page", ["README.md", "docs/ARCHITECTURE.md"])
def test_the_contracts_page_is_linked(page: str) -> None:
    """Task 2.2: README and ARCHITECTURE point at the contracts page; deleting the link fails."""
    text = (ROOT / page).read_text()
    assert "tool-contracts.md" in text, f"{page} does not link the contracts page"
