from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any, Mapping


class DocumentFormat(StrEnum):
    PDF = "pdf"
    DOCX = "docx"
    MARKDOWN = "markdown"
    TEXT = "text"
    XLSX = "xlsx"
    CSV = "csv"
    IMAGE = "image"


class BlockType(StrEnum):
    HEADING = "heading"
    PARAGRAPH = "paragraph"
    LIST = "list"
    TABLE = "table"
    IMAGE_OCR = "image_ocr"
    CODE = "code"


@dataclass(slots=True, frozen=True)
class SourceAnchor:
    """Internal source position. API views may intentionally hide page_number."""

    page_number: int | None = None
    bbox: tuple[float, float, float, float] | None = None
    paragraph_index: int | None = None
    line_start: int | None = None
    line_end: int | None = None
    sheet_name: str | None = None
    row_start: int | None = None
    row_end: int | None = None
    media_name: str | None = None


@dataclass(slots=True, frozen=True)
class ParsedBlock:
    block_id: str
    kind: BlockType
    text: str
    heading_path: tuple[str, ...] = ()
    anchor: SourceAnchor = field(default_factory=SourceAnchor)
    structured_data: Mapping[str, Any] = field(default_factory=dict)
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True, frozen=True)
class ParsedDocument:
    document_id: str
    filename: str
    document_format: DocumentFormat
    mime_type: str
    sha256: str
    blocks: tuple[ParsedBlock, ...]
    warnings: tuple[str, ...] = ()
    parser: str = "native"
    metadata: Mapping[str, Any] = field(default_factory=dict)

    @property
    def character_count(self) -> int:
        return sum(len(block.text) for block in self.blocks)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
