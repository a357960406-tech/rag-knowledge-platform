from __future__ import annotations

import io
import mimetypes
import zipfile
from dataclasses import dataclass
from pathlib import Path

from .document_types import DocumentFormat


class UnsupportedDocumentError(ValueError):
    pass


class DocumentFormatMismatchError(ValueError):
    pass


@dataclass(slots=True, frozen=True)
class DetectedDocument:
    document_format: DocumentFormat
    mime_type: str
    extension: str


EXTENSION_FORMATS = {
    ".pdf": DocumentFormat.PDF,
    ".docx": DocumentFormat.DOCX,
    ".md": DocumentFormat.MARKDOWN,
    ".txt": DocumentFormat.TEXT,
    ".xlsx": DocumentFormat.XLSX,
    ".csv": DocumentFormat.CSV,
    ".png": DocumentFormat.IMAGE,
    ".jpg": DocumentFormat.IMAGE,
    ".jpeg": DocumentFormat.IMAGE,
    ".webp": DocumentFormat.IMAGE,
}

FORMAT_MIME = {
    DocumentFormat.PDF: "application/pdf",
    DocumentFormat.DOCX: (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    ),
    DocumentFormat.MARKDOWN: "text/markdown",
    DocumentFormat.TEXT: "text/plain",
    DocumentFormat.XLSX: (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    ),
    DocumentFormat.CSV: "text/csv",
}


def _magic_format(data: bytes) -> tuple[DocumentFormat | None, str | None]:
    if data.startswith(b"%PDF-"):
        return DocumentFormat.PDF, "application/pdf"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return DocumentFormat.IMAGE, "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return DocumentFormat.IMAGE, "image/jpeg"
    if data[:4] in {b"RIFF"} and data[8:12] == b"WEBP":
        return DocumentFormat.IMAGE, "image/webp"
    if data.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                names = set(archive.namelist())
            if any(name.startswith("word/") for name in names):
                return DocumentFormat.DOCX, FORMAT_MIME[DocumentFormat.DOCX]
            if any(name.startswith("xl/") for name in names):
                return DocumentFormat.XLSX, FORMAT_MIME[DocumentFormat.XLSX]
        except (zipfile.BadZipFile, OSError):
            pass
    return None, None


def detect_document_bytes(data: bytes, filename: str) -> DetectedDocument:
    extension = Path(filename).suffix.casefold()
    expected = EXTENSION_FORMATS.get(extension)
    if expected is None:
        supported = ", ".join(sorted(EXTENSION_FORMATS))
        raise UnsupportedDocumentError(
            f"不支持文件 {filename!r}；可用格式：{supported}"
        )
    magic, magic_mime = _magic_format(data)
    if magic is not None and magic != expected:
        raise DocumentFormatMismatchError(
            f"文件扩展名 {extension} 与内容格式 {magic.value} 不一致"
        )
    # Binary formats need a valid signature. Text formats intentionally rely on
    # the extension because CSV/Markdown/plain text share no reliable magic.
    if expected in {DocumentFormat.PDF, DocumentFormat.DOCX, DocumentFormat.XLSX}:
        if magic != expected:
            raise DocumentFormatMismatchError(f"{filename!r} 不是有效的 {expected.value} 文件")
    if expected == DocumentFormat.IMAGE and magic != DocumentFormat.IMAGE:
        raise DocumentFormatMismatchError(f"{filename!r} 不是受支持的图片文件")
    guessed_mime = mimetypes.guess_type(filename)[0]
    mime_type = magic_mime or FORMAT_MIME.get(expected) or guessed_mime or "text/plain"
    return DetectedDocument(expected, mime_type, extension)


def detect_document_file(path: str | Path) -> DetectedDocument:
    file_path = Path(path)
    # OOXML detection needs the central directory, so read the complete upload.
    return detect_document_bytes(file_path.read_bytes(), file_path.name)
