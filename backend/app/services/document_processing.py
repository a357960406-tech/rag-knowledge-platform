from __future__ import annotations

import asyncio
import hashlib
from pathlib import Path

from app.providers.base import OcrModel

from .document_detection import detect_document_bytes
from .document_parsers import DoclingParseError, DoclingParser, PARSER_TYPES
from .document_types import ParsedDocument


class DocumentProcessingService:
    """Detect and parse one uploaded file into normalized structured blocks."""

    def __init__(
        self, *, ocr_model: OcrModel | None = None, prefer_docling: bool = True
    ) -> None:
        self.ocr_model = ocr_model
        self.prefer_docling = prefer_docling

    async def process_file(
        self, path: str | Path, *, document_id: str | None = None
    ) -> ParsedDocument:
        file_path = Path(path)
        data = await asyncio.to_thread(file_path.read_bytes)
        return await self.process_bytes(
            data, filename=file_path.name, document_id=document_id
        )

    async def process_bytes(
        self,
        data: bytes,
        *,
        filename: str,
        document_id: str | None = None,
    ) -> ParsedDocument:
        if not data:
            raise ValueError("不能处理空文件")
        digest = hashlib.sha256(data).hexdigest()
        resolved_id = document_id or digest[:32]
        detected = detect_document_bytes(data, filename)
        parser_type = PARSER_TYPES[detected.document_format]
        parser = parser_type(ocr_model=self.ocr_model)
        docling_warning: str | None = None
        if self.prefer_docling and detected.document_format.value in {"pdf", "docx"}:
            docling = DoclingParser(ocr_model=self.ocr_model)
            try:
                blocks, warnings, metadata = await docling.parse(
                    data,
                    document_id=resolved_id,
                    filename=filename,
                    detected=detected,
                )
                parser = docling
            except DoclingParseError as exc:
                docling_warning = str(exc)
                blocks, warnings, metadata = await parser.parse(
                    data,
                    document_id=resolved_id,
                    filename=filename,
                    detected=detected,
                )
        else:
            blocks, warnings, metadata = await parser.parse(
                data,
                document_id=resolved_id,
                filename=filename,
                detected=detected,
            )
        if docling_warning:
            warnings = (*warnings, f"已使用原生解析器降级：{docling_warning}")
        if not blocks:
            warnings = (*warnings, "文档未产生可索引内容")
        return ParsedDocument(
            resolved_id,
            filename,
            detected.document_format,
            detected.mime_type,
            digest,
            blocks,
            warnings,
            parser.parser_name,
            metadata,
        )
