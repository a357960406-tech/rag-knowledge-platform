from __future__ import annotations

import io
import importlib.util
import unittest

from app.providers.mock import DeterministicEmbeddingModel, DeterministicOcrModel
from app.services.chunking import ChunkConfig, StructureAwareChunker
from app.services.document_detection import DocumentFormatMismatchError, detect_document_bytes
from app.services.document_processing import DocumentProcessingService
from app.services.document_types import (
    BlockType,
    DocumentFormat,
    ParsedBlock,
    ParsedDocument,
    SourceAnchor,
)
from app.services.ingestion import KnowledgeIngestionService


class DocumentProcessingTests(unittest.IsolatedAsyncioTestCase):
    def test_selectable_chunk_strategies_use_distinct_boundaries(self) -> None:
        document = ParsedDocument(
            document_id="strategy-doc",
            filename="strategy.md",
            document_format=DocumentFormat.MARKDOWN,
            mime_type="text/markdown",
            sha256="0" * 64,
            blocks=(
                ParsedBlock("h1", BlockType.HEADING, "第一章", ("第一章",), SourceAnchor(page_number=1)),
                ParsedBlock("p1", BlockType.PARAGRAPH, "甲" * 70 + "。", ("第一章",), SourceAnchor(page_number=1)),
                ParsedBlock("h2", BlockType.HEADING, "第二章", ("第二章",), SourceAnchor(page_number=2)),
                ParsedBlock("p2", BlockType.PARAGRAPH, "乙" * 70 + "。", ("第二章",), SourceAnchor(page_number=2)),
            ),
        )

        length_chunks = StructureAwareChunker(
            ChunkConfig(strategy="length", max_chars=100, overlap_chars=0)
        ).split(document)
        self.assertGreaterEqual(len(length_chunks), 2)
        self.assertTrue(all(chunk.metadata["strategy"] == "length" for chunk in length_chunks))

        page_chunks = StructureAwareChunker(
            ChunkConfig(strategy="page", max_chars=200, overlap_chars=0)
        ).split(document)
        self.assertEqual([chunk.metadata["page_number"] for chunk in page_chunks], [1, 2])

        heading_chunks = StructureAwareChunker(
            ChunkConfig(strategy="heading", max_chars=200, overlap_chars=0)
        ).split(document)
        self.assertEqual(len(heading_chunks), 2)
        self.assertIn("第一章", heading_chunks[0].content)
        self.assertIn("第二章", heading_chunks[1].content)

        regex_chunks = StructureAwareChunker(
            ChunkConfig(
                strategy="regex",
                max_chars=100,
                overlap_chars=0,
                regex_pattern=r"第二章",
            )
        ).split(document)
        self.assertEqual(len(regex_chunks), 2)
        self.assertTrue(all(chunk.metadata["strategy"] == "regex" for chunk in regex_chunks))

        separator_chunks = StructureAwareChunker(
            ChunkConfig(
                strategy="separator",
                max_chars=100,
                overlap_chars=0,
                separators=("。",),
            )
        ).split(document)
        self.assertEqual(len(separator_chunks), 2)
        self.assertTrue(all(chunk.content.endswith("。") for chunk in separator_chunks))

    async def test_markdown_preserves_heading_table_and_line_anchors(self) -> None:
        source = (
            "# 差旅制度\n\n普通员工住宿标准为每晚 500 元。\n\n"
            "## 城市标准\n\n| 城市 | 上限 |\n| --- | --- |\n| 上海 | 600 |\n"
        ).encode()
        service = DocumentProcessingService()
        document = await service.process_bytes(source, filename="policy.md", document_id="doc-1")

        self.assertEqual(document.document_format, DocumentFormat.MARKDOWN)
        self.assertEqual(
            [block.kind for block in document.blocks],
            [BlockType.HEADING, BlockType.PARAGRAPH, BlockType.HEADING, BlockType.TABLE],
        )
        self.assertEqual(document.blocks[-1].structured_data["headers"], ["城市", "上限"])
        self.assertEqual(document.blocks[-1].heading_path, ("差旅制度", "城市标准"))

    async def test_image_is_sent_to_configured_ocr(self) -> None:
        service = DocumentProcessingService(ocr_model=DeterministicOcrModel())
        fake_png = b"\x89PNG\r\n\x1a\n" + b"test-payload"
        document = await service.process_bytes(fake_png, filename="scan.png")
        self.assertEqual(document.document_format, DocumentFormat.IMAGE)
        self.assertEqual(document.blocks[0].kind, BlockType.IMAGE_OCR)
        self.assertIn("图像校验码", document.blocks[0].text)

    @unittest.skipUnless(importlib.util.find_spec("docx"), "python-docx is optional")
    async def test_docx_extracts_paragraphs_and_tables(self) -> None:
        from docx import Document

        source = Document()
        source.add_heading("采购制度", level=1)
        source.add_paragraph("采购金额超过一万元需要审批。")
        table = source.add_table(rows=2, cols=2)
        table.rows[0].cells[0].text = "金额"
        table.rows[0].cells[1].text = "审批人"
        table.rows[1].cells[0].text = "10000"
        table.rows[1].cells[1].text = "部门负责人"
        buffer = io.BytesIO()
        source.save(buffer)

        document = await DocumentProcessingService().process_bytes(
            buffer.getvalue(), filename="采购制度.docx", document_id="docx-1"
        )
        self.assertEqual(document.document_format, DocumentFormat.DOCX)
        self.assertIn(BlockType.PARAGRAPH, [block.kind for block in document.blocks])
        table_block = next(block for block in document.blocks if block.kind == BlockType.TABLE)
        self.assertEqual(table_block.structured_data["headers"], ["金额", "审批人"])
        self.assertEqual(document.parser, "native")

    async def test_csv_detects_header_and_rows(self) -> None:
        document = await DocumentProcessingService().process_bytes(
            "姓名,部门\n张三,研发\n李四,财务\n".encode(),
            filename="员工.csv",
            document_id="csv-1",
        )
        self.assertEqual(document.document_format, DocumentFormat.CSV)
        self.assertEqual(document.blocks[0].structured_data["headers"], ["姓名", "部门"])
        self.assertEqual(len(document.blocks[0].structured_data["rows"]), 2)

    async def test_table_row_strategy_preserves_headers_per_row(self) -> None:
        document = await DocumentProcessingService().process_bytes(
            "产品,价格\n设备A,100\n设备B,200\n".encode(), filename="价格.csv", document_id="rows-1"
        )
        chunks = StructureAwareChunker(ChunkConfig(strategy="table_rows", table_rows_per_chunk=1)).split(document)
        self.assertEqual(len(chunks), 2)
        self.assertTrue(all("产品" in chunk.content and "价格" in chunk.content for chunk in chunks))
        self.assertIn("设备A", chunks[0].content)
        self.assertNotIn("设备B", chunks[0].content)
        self.assertIn("设备B", chunks[1].content)

    @unittest.skipUnless(importlib.util.find_spec("openpyxl"), "openpyxl is optional")
    async def test_xlsx_and_structure_aware_table_chunks_repeat_headers(self) -> None:
        from openpyxl import Workbook

        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "费用"
        sheet.append(["城市", "标准"])
        for index in range(5):
            sheet.append([f"城市{index}", index * 100])
        buffer = io.BytesIO()
        workbook.save(buffer)
        workbook.close()

        document = await DocumentProcessingService().process_bytes(
            buffer.getvalue(), filename="费用.xlsx", document_id="sheet-doc"
        )
        chunks = StructureAwareChunker(
            ChunkConfig(max_chars=200, overlap_chars=0, table_rows_per_chunk=2)
        ).split(document)
        self.assertEqual(len(chunks), 3)
        self.assertTrue(all("| 城市 | 标准 |" in chunk.content for chunk in chunks))
        self.assertEqual(chunks[0].anchors[0].sheet_name, "费用")

    async def test_ingestion_returns_one_vector_per_chunk(self) -> None:
        service = KnowledgeIngestionService(
            document_processor=DocumentProcessingService(),
            chunker=StructureAwareChunker(ChunkConfig(max_chars=160, overlap_chars=20)),
            embedding_model=DeterministicEmbeddingModel(dimension=16),
            embedding_batch_size=2,
        )
        artifact = await service.process_bytes(
            ("企业知识库用于统一管理制度。\n\n" * 20).encode(),
            filename="intro.txt",
            document_id="intro",
        )
        self.assertGreater(len(artifact.chunks), 1)
        self.assertEqual(len(artifact.chunks), len(artifact.vectors))
        self.assertEqual(artifact.vector_dimension, 16)

    def test_binary_extension_mismatch_is_rejected(self) -> None:
        with self.assertRaises(DocumentFormatMismatchError):
            detect_document_bytes(b"not a pdf", "fake.pdf")


if __name__ == "__main__":
    unittest.main()
