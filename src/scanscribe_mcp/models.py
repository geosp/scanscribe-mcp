"""The reply models: one canonical producer per tool reply shape, and their output schemas (D3).

Each model declares every field its reply can carry, with a description on every field (R1), and
reuses the ``JobState`` and ``Step`` enums for ``state`` and ``step``. A builder passes exactly the
fields its branch sets and dumps ``mode="json", exclude_unset=True`` so the key set matches the
reply the code builds today: present nulls stay present (they were passed), absent keys stay
absent (never set). The same class yields the advertised ``outputSchema`` through
``model_json_schema()``.

``extra="forbid"`` makes the advertised schema reject a key the model never declares, so a payload
that grows a stray field fails validation rather than reaching a client. It cannot forbid a
wrong-*branch* key set on the merged ``get_ocr_result`` model (both branches' fields are declared),
which is why the contract tests also assert that reply's present-key set against its branch rule
(R2's third scenario).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .jobs import JobState, Step

INPUT_KINDS: tuple[str, ...] = ("folder", "file", "pdf", "zip", "images")
"""The ``input`` values a reply can carry: ``folder``/``file`` from a local path, ``pdf``/``zip``/
``images`` from an upload. Pinned to the kinds produced in ``ocr_service.py`` and ``uploads.py``."""

Engine = Literal["docling"]
Format = Literal["text", "markdown", "json"]
InputKind = Literal["folder", "file", "pdf", "zip", "images"]


class ReplyModel(BaseModel):
    """Base for every reply model: forbid unknown fields, so the schema is exact."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class JobReply(ReplyModel):
    """The status reply shared by ``start_ocr_job``, ``get_ocr_job`` and ``cancel_ocr_job``.

    A job reply always names its ``job_id``, ``state``, ``input`` and ``dpi``. The engine options
    differ by engine: a Docling job adds ``engine`` (always ``docling``) and ``format``, a Paddle
    job adds ``lang`` and ``columns``. The progress and timing fields appear only while the job is
    running or in the state that reports them.
    """

    job_id: str = Field(description="The id the job was created with.")
    state: JobState = Field(description="The job's state.")
    input: InputKind = Field(description="The kind of input the job reads.")
    dpi: int = Field(description="Resolution the job renders PDF pages at.")
    engine: Engine | None = Field(
        default=None,
        description="The job's engine: only set on a Docling job, always `docling`.",
    )
    format: Format | None = Field(
        default=None,
        description="Result format of a Docling job: text, markdown or json.",
    )
    lang: str | None = Field(default=None, description="OCR language of a Paddle job.")
    columns: int | None = Field(default=None, description="Text columns per page of a Paddle job.")
    truncated_pages: list[int] | None = Field(
        default=None,
        description="A succeeded Docling job's pages cut off at the model's output limit.",
    )
    unreadable_pages: list[int] | None = Field(
        default=None,
        description="A succeeded Docling job's pages the model's output couldn't be read for.",
    )
    step: Step | None = Field(
        default=None, description="What a running job is doing, in this order."
    )
    page: int | None = Field(default=None, description="The page a running job is on (1-based).")
    total: int | None = Field(
        default=None, description="The job's total number of pages, once known."
    )
    page_seconds: float | None = Field(
        default=None, description="Seconds a running job has spent on the current page."
    )
    device: str | None = Field(
        default=None, description="The device the engine runs on, once loaded."
    )
    error: str | None = Field(default=None, description="Why a failed or expired job ended.")
    queued_seconds: float | None = Field(
        default=None, description="Seconds a queued job has waited in the queue."
    )
    run_seconds: float | None = Field(
        default=None, description="Seconds a started job has run, or ran before it ended."
    )
    page_images: int | None = Field(
        default=None,
        description="The number of page images the input has, when a start reply knows it.",
    )
    files: list[str] | None = Field(
        default=None,
        description="The names of the uploaded files a started job took.",
    )
    cancel_requested: bool | None = Field(
        default=None,
        description="Whether cancel_ocr_job changed anything: False for a finished job.",
    )
    message: str = Field(
        description="The human-readable summary, the first text block mirrored into the reply."
    )


class OcrResultReply(ReplyModel):
    """``get_ocr_result``'s reply: one model for its two success shapes.

    A read reply reports the page range returned, whether the text is inline, the text itself and
    where to continue; a write reply (``output_path``, stdio only) reports the file written. Each
    field's description names the branch that sets it.
    """

    job_id: str = Field(description="The succeeded job the text comes from.")
    pages: int = Field(description="The job's total number of pages.")
    first_page: int | None = Field(
        default=None, description="Read: the first page returned, or null when no text fits."
    )
    last_page: int | None = Field(
        default=None, description="Read: the last page returned, or null when no text fits."
    )
    next_first_page: int | None = Field(
        default=None,
        description="Read: the page to ask for to continue a cut result, else null.",
    )
    inline: bool | None = Field(
        default=None, description="Read: whether the text is returned inline in this reply."
    )
    text: str | None = Field(
        default=None,
        description="Read: the page-marked text inline, or null over the inline limit.",
    )
    chars: int | None = Field(
        default=None,
        description="Characters returned (whole: the full length); write: the length written.",
    )
    schema_resource: str | None = Field(
        default=None,
        alias="schema",
        description="A JSON job: the MCP resource URI of its schema.",
    )
    truncated_pages: list[int] | None = Field(
        default=None,
        description="A succeeded Docling job's pages cut off at the model's output limit.",
    )
    unreadable_pages: list[int] | None = Field(
        default=None,
        description="A succeeded Docling job's pages the model's output couldn't be read for.",
    )
    document: str | None = Field(
        default=None,
        description="Read over HTTP: the id of the stored whole-text document.",
    )
    url: str | None = Field(
        default=None,
        description="Read over HTTP: the download URL of the stored whole-text document.",
    )
    output_path: str | None = Field(
        default=None, description="Write (stdio): the file the whole text was written to."
    )
    message: str = Field(
        description="The human-readable summary, the first text block mirrored into the reply."
    )


class UploadedFile(ReplyModel):
    """One file uploaded through a link, as ``check_upload`` lists it (also ``extra="forbid"``)."""

    id: str = Field(description="The stored document id of the file.")
    filename: str = Field(description="The file's stored name.")
    size: int = Field(description="The file's size in bytes.")


class UploadStatusReply(ReplyModel):
    """``check_upload``'s reply: what arrived through a link and whether it still takes more."""

    upload_id: str = Field(description="The link's upload_id.")
    files: list[UploadedFile] = Field(
        description="The files uploaded so far, in arrival order; empty before any arrives."
    )
    in_progress: int = Field(
        description="Upload requests the link is still answering; no job starts while one is open."
    )
    remaining: int = Field(description="Files the link still takes; 0 once closed or expired.")
    expired: bool = Field(description="Whether the link is past its upload window.")
    closed: bool = Field(
        description="Whether a job has taken the link's files, so it takes no more."
    )
    message: str = Field(
        description="The human-readable summary, the first text block mirrored into the reply."
    )


class UploadLinkReply(ReplyModel):
    """``create_upload_link``'s reply: an upload-only link and the id that manages it."""

    upload_url: str = Field(
        description="The upload-only URL to POST the pages to (a browser form or curl)."
    )
    upload_id: str = Field(
        description="The non-secret handle that lists what arrived and starts a job."
    )
    expires_in_s: float = Field(description="Seconds the link accepts new uploads.")
    max_files: int = Field(description="How many files the link accepts.")
    max_bytes: int = Field(description="How many bytes the link's files may hold in all.")
    message: str = Field(
        description="The human-readable summary, the first text block mirrored into the reply."
    )
