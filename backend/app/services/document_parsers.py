from __future__ import annotations

import asyncio
import csv
import hashlib
import io
import re
import zipfile
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Iterable, Sequence

from app.providers.base import OcrModel, OcrResult

from .document_detection import DetectedDocument
from .document_types import BlockType, DocumentFormat, ParsedBlock, SourceAnchor


def stable_block_id(document_id: str, ordinal: int, text: str) -> str:
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
    return f"{document_id}:{ordinal:06d}:{digest}"


def decode_text(data: bytes) -> tuple[str, str]:
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return data.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace"), "utf-8-replace"


def _markdown_table(lines: Sequence[str]) -> tuple[list[str], list[list[str]]]:
    def cells(line: str) -> list[str]:
        return [value.strip() for value in line.strip().strip("|").split("|")]

    headers = cells(lines[0])
    rows = [cells(line) for line in lines[2:]]
    return headers, rows


def _table_markdown(headers: Sequence[Any], rows: Sequence[Sequence[Any]]) -> str:
    clean_headers = [str(value if value is not None else "") for value in headers]
    if not clean_headers:
        clean_headers = ["值"]
    lines = [
        "| " + " | ".join(clean_headers) + " |",
        "| " + " | ".join("---" for _ in clean_headers) + " |",
    ]
    for row in rows:
        normalized = [str(value if value is not None else "") for value in row]
        normalized.extend([""] * (len(clean_headers) - len(normalized)))
        lines.append("| " + " | ".join(normalized[: len(clean_headers)]) + " |")
    return "\n".join(lines)


class DocumentParser(ABC):
    parser_name = "native"

    def __init__(self, *, ocr_model: OcrModel | None = None) -> None:
        self.ocr_model = ocr_model

    @abstractmethod
    async def parse(
        self,
        data: bytes,
        *,
        document_id: str,
        filename: str,
        detected: DetectedDocument,
    ) -> tuple[tuple[ParsedBlock, ...], tuple[str, ...], dict[str, Any]]:
        raise NotImplementedError

    def ocr_blocks(
        self,
        result: OcrResult,
        *,
        document_id: str,
        ordinal: int,
        heading_path: tuple[str, ...] = (),
        anchor: SourceAnchor | None = None,
    ) -> list[ParsedBlock]:
        blocks: list[ParsedBlock] = []
        kind_map = {
            "heading": BlockType.HEADING,
            "paragraph": BlockType.IMAGE_OCR,
            "table": BlockType.TABLE,
            "list": BlockType.LIST,
            "unknown": BlockType.IMAGE_OCR,
        }
        for offset, value in enumerate(result.blocks):
            text = value.text.strip()
            if not text:
                continue
            resolved_anchor = anchor or SourceAnchor(bbox=value.bbox)
            blocks.append(
                ParsedBlock(
                    stable_block_id(document_id, ordinal + offset, text),
                    kind_map[value.kind],
                    text,
                    heading_path,
                    resolved_anchor,
                    metadata={
                        "ocr_model": result.model,
                        "ocr_confidence": value.confidence,
                        **dict(value.metadata),
                    },
                )
            )
        return blocks


class MarkdownParser(DocumentParser):
    async def parse(
        self,
        data: bytes,
        *,
        document_id: str,
        filename: str,
        detected: DetectedDocument,
    ) -> tuple[tuple[ParsedBlock, ...], tuple[str, ...], dict[str, Any]]:
        text, encoding = decode_text(data)
        blocks: list[ParsedBlock] = []
        heading_levels: list[str] = []
        paragraph: list[str] = []
        start_line = 1
        lines = text.replace("\r\n", "\n").split("\n")
        in_code = False
        code: list[str] = []
        code_start = 1

        def add(kind: BlockType, value: str, line_start: int, line_end: int) -> None:
            cleaned = value.strip()
            if cleaned:
                blocks.append(
                    ParsedBlock(
                        stable_block_id(document_id, len(blocks), cleaned),
                        kind,
                        cleaned,
                        tuple(heading_levels),
                        SourceAnchor(line_start=line_start, line_end=line_end),
                    )
                )

        def flush_paragraph(end_line: int) -> None:
            nonlocal paragraph
            if paragraph:
                joined = "\n".join(paragraph)
                kind = BlockType.LIST if re.match(r"^\s*(?:[-*+] |\d+[.)] )", joined) else BlockType.PARAGRAPH
                add(kind, joined, start_line, end_line)
                paragraph = []

        index = 0
        while index < len(lines):
            line_number = index + 1
            line = lines[index]
            stripped = line.strip()
            if stripped.startswith("```"):
                if not in_code:
                    flush_paragraph(line_number - 1)
                    in_code = True
                    code_start = line_number
                    code = [line]
                else:
                    code.append(line)
                    add(BlockType.CODE, "\n".join(code), code_start, line_number)
                    in_code = False
                    code = []
                index += 1
                continue
            if in_code:
                code.append(line)
                index += 1
                continue
            heading_match = re.match(r"^(#{1,6})\s+(.+?)\s*#*$", stripped)
            if heading_match:
                flush_paragraph(line_number - 1)
                level = len(heading_match.group(1))
                title = heading_match.group(2).strip()
                heading_levels[level - 1 :] = [title]
                add(BlockType.HEADING, title, line_number, line_number)
                index += 1
                continue
            if (
                "|" in stripped
                and index + 1 < len(lines)
                and re.match(r"^\|?\s*:?-{3,}", lines[index + 1].strip())
            ):
                flush_paragraph(line_number - 1)
                table_lines = [stripped, lines[index + 1].strip()]
                table_start = line_number
                index += 2
                while index < len(lines) and "|" in lines[index]:
                    table_lines.append(lines[index].strip())
                    index += 1
                headers, rows = _markdown_table(table_lines)
                value = "\n".join(table_lines)
                blocks.append(
                    ParsedBlock(
                        stable_block_id(document_id, len(blocks), value),
                        BlockType.TABLE,
                        value,
                        tuple(heading_levels),
                        SourceAnchor(line_start=table_start, line_end=index),
                        {"headers": headers, "rows": rows},
                    )
                )
                continue
            if not stripped:
                flush_paragraph(line_number - 1)
            else:
                if not paragraph:
                    start_line = line_number
                paragraph.append(line)
            index += 1
        if in_code:
            add(BlockType.CODE, "\n".join(code), code_start, len(lines))
        flush_paragraph(len(lines))
        return tuple(blocks), (), {"encoding": encoding}


class TextParser(DocumentParser):
    async def parse(
        self,
        data: bytes,
        *,
        document_id: str,
        filename: str,
        detected: DetectedDocument,
    ) -> tuple[tuple[ParsedBlock, ...], tuple[str, ...], dict[str, Any]]:
        text, encoding = decode_text(data)
        blocks: list[ParsedBlock] = []
        for paragraph_index, match in enumerate(re.finditer(r"\S(?:.*?\S)?(?=\n\s*\n|\Z)", text, re.S)):
            value = match.group(0).strip()
            line_start = text.count("\n", 0, match.start()) + 1
            line_end = line_start + value.count("\n")
            blocks.append(
                ParsedBlock(
                    stable_block_id(document_id, len(blocks), value),
                    BlockType.PARAGRAPH,
                    value,
                    anchor=SourceAnchor(
                        paragraph_index=paragraph_index,
                        line_start=line_start,
                        line_end=line_end,
                    ),
                )
            )
        return tuple(blocks), (), {"encoding": encoding}


class CsvParser(DocumentParser):
    async def parse(
        self,
        data: bytes,
        *,
        document_id: str,
        filename: str,
        detected: DetectedDocument,
    ) -> tuple[tuple[ParsedBlock, ...], tuple[str, ...], dict[str, Any]]:
        text, encoding = decode_text(data)
        sample = text[:8192]
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel
        rows = list(csv.reader(io.StringIO(text), dialect))
        if not rows:
            return (), ("CSV 文件为空",), {"encoding": encoding}
        headers = [value.strip() or f"列{index + 1}" for index, value in enumerate(rows[0])]
        body = rows[1:]
        value = _table_markdown(headers, body)
        block = ParsedBlock(
            stable_block_id(document_id, 0, value),
            BlockType.TABLE,
            value,
            anchor=SourceAnchor(row_start=2 if body else 1, row_end=len(rows)),
            structured_data={"headers": headers, "rows": body},
            metadata={"dialect": dialect.delimiter},
        )
        return (block,), (), {"encoding": encoding, "row_count": len(body)}


class XlsxParser(DocumentParser):
    async def parse(
        self,
        data: bytes,
        *,
        document_id: str,
        filename: str,
        detected: DetectedDocument,
    ) -> tuple[tuple[ParsedBlock, ...], tuple[str, ...], dict[str, Any]]:
        try:
            from openpyxl import load_workbook
        except ImportError as exc:  # pragma: no cover - deployment guard
            raise RuntimeError("openpyxl is required to parse XLSX files") from exc
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        blocks: list[ParsedBlock] = []
        warnings: list[str] = []
        for worksheet in workbook.worksheets:
            rows = [list(row) for row in worksheet.iter_rows(values_only=True)]
            while rows and not any(value not in (None, "") for value in rows[-1]):
                rows.pop()
            if not rows:
                warnings.append(f"工作表 {worksheet.title!r} 为空")
                continue
            width = max(len(row) for row in rows)
            headers = [
                str(rows[0][column] if column < len(rows[0]) and rows[0][column] not in (None, "") else f"列{column + 1}")
                for column in range(width)
            ]
            body = [row + [None] * (width - len(row)) for row in rows[1:]]
            value = _table_markdown(headers, body)
            blocks.append(
                ParsedBlock(
                    stable_block_id(document_id, len(blocks), value),
                    BlockType.TABLE,
                    value,
                    (worksheet.title,),
                    SourceAnchor(
                        sheet_name=worksheet.title,
                        row_start=2 if body else 1,
                        row_end=len(rows),
                    ),
                    {"headers": headers, "rows": body},
                    {"max_column": width},
                )
            )
        workbook.close()
        return tuple(blocks), tuple(warnings), {"sheet_count": len(workbook.sheetnames)}


class DocxParser(DocumentParser):
    async def parse(
        self,
        data: bytes,
        *,
        document_id: str,
        filename: str,
        detected: DetectedDocument,
    ) -> tuple[tuple[ParsedBlock, ...], tuple[str, ...], dict[str, Any]]:
        try:
            from docx import Document
            from docx.table import Table
            from docx.text.paragraph import Paragraph
        except ImportError as exc:  # pragma: no cover - deployment guard
            raise RuntimeError("python-docx is required to parse DOCX files") from exc

        document = Document(io.BytesIO(data))
        blocks: list[ParsedBlock] = []
        warnings: list[str] = []
        heading_levels: list[str] = []
        paragraph_index = 0
        body = document.element.body
        for child in body.iterchildren():
            if child.tag.endswith("}p"):
                paragraph = Paragraph(child, document)
                value = paragraph.text.strip()
                if not value:
                    paragraph_index += 1
                    continue
                style_name = paragraph.style.name if paragraph.style else ""
                match = re.match(r"(?:Heading|标题)\s*(\d+)", style_name, re.I)
                if match:
                    level = max(1, min(6, int(match.group(1))))
                    heading_levels[level - 1 :] = [value]
                    kind = BlockType.HEADING
                elif style_name.casefold().startswith(("list", "列表")):
                    kind = BlockType.LIST
                else:
                    kind = BlockType.PARAGRAPH
                blocks.append(
                    ParsedBlock(
                        stable_block_id(document_id, len(blocks), value),
                        kind,
                        value,
                        tuple(heading_levels),
                        SourceAnchor(paragraph_index=paragraph_index),
                    )
                )
                paragraph_index += 1
            elif child.tag.endswith("}tbl"):
                table = Table(child, document)
                rows = [[cell.text.strip() for cell in row.cells] for row in table.rows]
                if not rows:
                    continue
                headers, body_rows = rows[0], rows[1:]
                value = _table_markdown(headers, body_rows)
                blocks.append(
                    ParsedBlock(
                        stable_block_id(document_id, len(blocks), value),
                        BlockType.TABLE,
                        value,
                        tuple(heading_levels),
                        SourceAnchor(paragraph_index=paragraph_index),
                        {"headers": headers, "rows": body_rows},
                    )
                )

        media_count = 0
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            for name in sorted(archive.namelist()):
                if not name.startswith("word/media/"):
                    continue
                media_count += 1
                if self.ocr_model is None:
                    continue
                image = archive.read(name)
                mime = _image_mime(name, image)
                if mime is None:
                    warnings.append(f"无法识别内嵌图片格式：{name}")
                    continue
                result = await self.ocr_model.recognize(image, mime_type=mime)
                blocks.extend(
                    self.ocr_blocks(
                        result,
                        document_id=document_id,
                        ordinal=len(blocks),
                        heading_path=tuple(heading_levels),
                        anchor=SourceAnchor(media_name=Path(name).name),
                    )
                )
        if media_count and self.ocr_model is None:
            warnings.append(f"文档包含 {media_count} 张图片；未配置 OCR，图片内容未识别")
        return tuple(blocks), tuple(warnings), {"embedded_image_count": media_count}


def _image_mime(filename: str, data: bytes) -> str | None:
    lowered = filename.casefold()
    if data.startswith(b"\x89PNG") or lowered.endswith(".png"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff") or lowered.endswith((".jpg", ".jpeg")):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP" or lowered.endswith(".webp"):
        return "image/webp"
    return None


class ImageParser(DocumentParser):
    async def parse(
        self,
        data: bytes,
        *,
        document_id: str,
        filename: str,
        detected: DetectedDocument,
    ) -> tuple[tuple[ParsedBlock, ...], tuple[str, ...], dict[str, Any]]:
        if self.ocr_model is None:
            raise ValueError("图片文档需要配置云端 OCR 模型")
        result = await self.ocr_model.recognize(data, mime_type=detected.mime_type)
        blocks = self.ocr_blocks(
            result,
            document_id=document_id,
            ordinal=0,
            anchor=SourceAnchor(media_name=filename),
        )
        return tuple(blocks), (), {"ocr_model": result.model}


class PdfParser(DocumentParser):
    def __init__(
        self, *, ocr_model: OcrModel | None = None, min_text_chars: int = 20
    ) -> None:
        super().__init__(ocr_model=ocr_model)
        self.min_text_chars = min_text_chars

    async def parse(
        self,
        data: bytes,
        *,
        document_id: str,
        filename: str,
        detected: DetectedDocument,
    ) -> tuple[tuple[ParsedBlock, ...], tuple[str, ...], dict[str, Any]]:
        try:
            from pypdf import PdfReader
        except ImportError as exc:  # pragma: no cover - deployment guard
            raise RuntimeError("pypdf is required to parse PDF files") from exc
        reader = PdfReader(io.BytesIO(data))
        blocks: list[ParsedBlock] = []
        warnings: list[str] = []
        ocr_pages = 0
        embedded_images = 0
        tables_by_page = _extract_pdf_tables(data)
        table_count = 0
        for page_index, page in enumerate(reader.pages):
            page_number = page_index + 1
            text = (page.extract_text() or "").strip()
            if len(text) >= self.min_text_chars:
                blocks.append(
                    ParsedBlock(
                        stable_block_id(document_id, len(blocks), text),
                        BlockType.PARAGRAPH,
                        text,
                        anchor=SourceAnchor(page_number=page_number),
                    )
                )
            elif self.ocr_model is not None:
                rendered = _render_pdf_page(data, page_index)
                if rendered is not None:
                    ocr_pages += 1
                    result = await self.ocr_model.recognize(
                        rendered, mime_type="image/png"
                    )
                    blocks.extend(
                        self.ocr_blocks(
                            result,
                            document_id=document_id,
                            ordinal=len(blocks),
                            anchor=SourceAnchor(page_number=page_number),
                        )
                    )
                else:
                    warnings.append(
                        f"第 {page_number} 页疑似扫描页；缺少 PyMuPDF，无法渲染后 OCR"
                    )
            elif not text:
                warnings.append(f"第 {page_number} 页未提取到文字且未配置 OCR")

            for table_index, table in enumerate(tables_by_page.get(page_number, ())):
                if not table:
                    continue
                table_count += 1
                width = max(len(row) for row in table if row)
                normalized = [
                    list(row) + [None] * (width - len(row)) for row in table if row
                ]
                if not normalized:
                    continue
                headers = [
                    str(value if value not in (None, "") else f"列{index + 1}")
                    for index, value in enumerate(normalized[0])
                ]
                rows = normalized[1:]
                value = _table_markdown(headers, rows)
                blocks.append(
                    ParsedBlock(
                        stable_block_id(document_id, len(blocks), value),
                        BlockType.TABLE,
                        value,
                        anchor=SourceAnchor(page_number=page_number),
                        structured_data={"headers": headers, "rows": rows},
                        metadata={"table_index": table_index},
                    )
                )

            try:
                images: Iterable[Any] = page.images
            except Exception:
                images = ()
            for image in images:
                embedded_images += 1
                if self.ocr_model is None:
                    continue
                image_data = getattr(image, "data", b"")
                image_name = str(getattr(image, "name", f"page-{page_number}-image"))
                mime = _image_mime(image_name, image_data)
                if mime is None or not image_data:
                    continue
                result = await self.ocr_model.recognize(image_data, mime_type=mime)
                blocks.extend(
                    self.ocr_blocks(
                        result,
                        document_id=document_id,
                        ordinal=len(blocks),
                        anchor=SourceAnchor(
                            page_number=page_number, media_name=image_name
                        ),
                    )
                )
        if embedded_images and self.ocr_model is None:
            warnings.append(
                f"PDF 包含 {embedded_images} 张内嵌图片；未配置 OCR，图片内容未识别"
            )
        return (
            tuple(blocks),
            tuple(warnings),
            {
                "page_count": len(reader.pages),
                "ocr_page_count": ocr_pages,
                "embedded_image_count": embedded_images,
                "table_count": table_count,
            },
        )


def _render_pdf_page(data: bytes, page_index: int) -> bytes | None:
    try:
        import fitz
    except ImportError:
        return None
    document = fitz.open(stream=data, filetype="pdf")
    try:
        page = document.load_page(page_index)
        pixmap = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
        return pixmap.tobytes("png")
    finally:
        document.close()


def _extract_pdf_tables(data: bytes) -> dict[int, list[list[list[Any]]]]:
    """Use pdfplumber when installed; plain pypdf extraction remains usable."""

    try:
        import pdfplumber
    except ImportError:
        return {}
    tables: dict[int, list[list[list[Any]]]] = {}
    try:
        with pdfplumber.open(io.BytesIO(data)) as document:
            for page_number, page in enumerate(document.pages, start=1):
                extracted = page.extract_tables() or []
                if extracted:
                    tables[page_number] = extracted
    except Exception:
        # Table extraction is an enhancement. Text/OCR parsing should still
        # complete if a malformed layout trips pdfplumber.
        return {}
    return tables


class DoclingParseError(RuntimeError):
    pass


class DoclingParser(DocumentParser):
    """Optional high-fidelity parser with local OCR explicitly disabled."""

    parser_name = "docling"

    async def parse(
        self,
        data: bytes,
        *,
        document_id: str,
        filename: str,
        detected: DetectedDocument,
    ) -> tuple[tuple[ParsedBlock, ...], tuple[str, ...], dict[str, Any]]:
        markdown = await asyncio.to_thread(
            self._convert_to_markdown, data, filename, detected.document_format
        )
        markdown_parser = MarkdownParser(ocr_model=self.ocr_model)
        blocks, warnings, metadata = await markdown_parser.parse(
            markdown.encode("utf-8"),
            document_id=document_id,
            filename=filename,
            detected=detected,
        )
        # Docling's OCR stays off. Cloud OCR supplements scanned pages and
        # embedded images through our native parsers.
        if self.ocr_model is not None or not blocks:
            native_type = (
                PdfParser
                if detected.document_format == DocumentFormat.PDF
                else DocxParser
            )
            native_blocks, native_warnings, native_metadata = await native_type(
                ocr_model=self.ocr_model
            ).parse(
                data,
                document_id=document_id,
                filename=filename,
                detected=detected,
            )
            ocr_blocks = tuple(
                block
                for block in native_blocks
                if block.kind == BlockType.IMAGE_OCR
                or block.metadata.get("ocr_model")
            )
            if not blocks:
                blocks = native_blocks
            elif ocr_blocks:
                blocks = (*blocks, *ocr_blocks)
            warnings = (*warnings, *native_warnings)
            metadata = {**metadata, **native_metadata}
        return blocks, warnings, {**metadata, "docling": True}

    @staticmethod
    def _convert_to_markdown(
        data: bytes, filename: str, document_format: DocumentFormat
    ) -> str:
        try:
            from docling.datamodel.base_models import InputFormat
            from docling.datamodel.pipeline_options import PdfPipelineOptions
            from docling.document_converter import DocumentConverter, PdfFormatOption
        except ImportError as exc:
            raise DoclingParseError("Docling 未安装") from exc
        import tempfile

        try:
            with tempfile.TemporaryDirectory(prefix="knowledge-docling-") as directory:
                path = Path(directory) / filename
                path.write_bytes(data)
                if document_format == DocumentFormat.PDF:
                    options = PdfPipelineOptions()
                    options.do_ocr = False
                    options.do_table_structure = True
                    converter = DocumentConverter(
                        format_options={
                            InputFormat.PDF: PdfFormatOption(pipeline_options=options)
                        }
                    )
                else:
                    converter = DocumentConverter()
                result = converter.convert(path)
                return str(result.document.export_to_markdown())
        except Exception as exc:
            raise DoclingParseError(f"Docling 解析失败: {exc}") from exc


PARSER_TYPES: dict[DocumentFormat, type[DocumentParser]] = {
    DocumentFormat.PDF: PdfParser,
    DocumentFormat.DOCX: DocxParser,
    DocumentFormat.MARKDOWN: MarkdownParser,
    DocumentFormat.TEXT: TextParser,
    DocumentFormat.XLSX: XlsxParser,
    DocumentFormat.CSV: CsvParser,
    DocumentFormat.IMAGE: ImageParser,
}
