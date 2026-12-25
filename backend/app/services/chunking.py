from __future__ import annotations

import hashlib
import math
import re
from dataclasses import asdict, dataclass, field, replace
from typing import Any, Iterable, Mapping, Sequence

from .document_parsers import _table_markdown
from .document_types import BlockType, ParsedBlock, ParsedDocument, SourceAnchor


@dataclass(slots=True, frozen=True)
class ChunkConfig:
    strategy: str = "smart"
    max_chars: int = 1200
    overlap_chars: int = 120
    min_chars: int = 20
    table_rows_per_chunk: int = 20
    include_heading_prefix: bool = True
    regex_pattern: str = ""
    separators: tuple[str, ...] = ("。", "！", "？", "\n")
    child_max_chars: int | None = None
    child_overlap_chars: int | None = None

    def __post_init__(self) -> None:
        if self.strategy not in {"smart", "length", "page", "heading", "regex", "separator", "table_rows", "parent_child"}:
            raise ValueError("unsupported chunk strategy")
        if self.max_chars < 100:
            raise ValueError("max_chars must be at least 100")
        if not 0 <= self.overlap_chars < self.max_chars:
            raise ValueError("overlap_chars must be between 0 and max_chars")
        if self.table_rows_per_chunk < 1:
            raise ValueError("table_rows_per_chunk must be positive")
        if self.child_max_chars is not None and not 100 <= self.child_max_chars <= self.max_chars:
            raise ValueError("child_max_chars must be between 100 and max_chars")
        if self.child_overlap_chars is not None and not 0 <= self.child_overlap_chars < (self.child_max_chars or max(100, min(400, self.max_chars // 2))):
            raise ValueError("child_overlap_chars must be smaller than child_max_chars")
        if self.strategy == "regex":
            if not self.regex_pattern:
                raise ValueError("regex_pattern is required for regex strategy")
            re.compile(self.regex_pattern)
        if self.strategy == "separator" and not any(self.separators):
            raise ValueError("at least one separator is required")


@dataclass(slots=True, frozen=True)
class KnowledgeChunk:
    chunk_id: str
    document_id: str
    document_version: str
    filename: str
    content: str
    content_type: str
    token_count: int
    heading_path: tuple[str, ...] = ()
    anchors: tuple[SourceAnchor, ...] = ()
    content_hash: str = ""
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def estimate_tokens(text: str) -> int:
    """Cheap local estimate; provider usage remains authoritative."""

    chinese = len(re.findall(r"[\u3400-\u9fff]", text))
    non_chinese = re.sub(r"[\u3400-\u9fff]", " ", text)
    latin_words = len(re.findall(r"[A-Za-z0-9_]+|[^\sA-Za-z0-9_]", non_chinese))
    return max(1, chinese + math.ceil(latin_words * 1.3))


def _chunk_id(document_id: str, version: str, ordinal: int, content: str) -> tuple[str, str]:
    content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
    raw = f"{document_id}:{version}:{ordinal}:{content_hash}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32], content_hash


def _heading_prefix(path: Sequence[str]) -> str:
    return f"标题：{' > '.join(path)}\n" if path else ""


def _split_long_text(text: str, max_chars: int, overlap: int) -> list[str]:
    if len(text) <= max_chars:
        return [text]
    pieces: list[str] = []
    cursor = 0
    boundaries = re.compile(r"[。！？!?；;\n]")
    while cursor < len(text):
        hard_end = min(len(text), cursor + max_chars)
        if hard_end < len(text):
            candidates = [match.end() for match in boundaries.finditer(text, cursor, hard_end)]
            end = candidates[-1] if candidates and candidates[-1] > cursor + max_chars // 2 else hard_end
        else:
            end = hard_end
        piece = text[cursor:end].strip()
        if piece:
            pieces.append(piece)
        if end >= len(text):
            break
        cursor = max(cursor + 1, end - overlap)
    return pieces


class StructureAwareChunker:
    """Split text at block boundaries and tables only at complete row boundaries."""

    version = "structure-v1"

    def __init__(self, config: ChunkConfig | None = None) -> None:
        self.config = config or ChunkConfig()

    def split(
        self, document: ParsedDocument, *, document_version: str = "1"
    ) -> tuple[KnowledgeChunk, ...]:
        if self.config.strategy == "parent_child":
            parents = StructureAwareChunker(replace(self.config, strategy="smart")).split(document, document_version=document_version)
            children: list[KnowledgeChunk] = []
            child_size = self.config.child_max_chars or max(100, min(400, self.config.max_chars // 2))
            child_overlap = self.config.child_overlap_chars if self.config.child_overlap_chars is not None else min(self.config.overlap_chars, child_size // 4)
            for parent in parents:
                pieces = [parent.content] if parent.content_type == "table" else _split_long_text(parent.content, child_size, child_overlap)
                for piece in pieces:
                    children.append(self._make_chunk(document, document_version, len(children), piece, parent.content_type, parent.heading_path, parent.anchors, {"strategy": "parent_child", "parent_id": parent.chunk_id, "parent_content": parent.content}))
            return tuple(children)
        if self.config.strategy == "table_rows":
            return StructureAwareChunker(replace(self.config, strategy="smart")).split(document, document_version=document_version)
        if self.config.strategy == "length":
            return self._split_flat(document, document_version=document_version)
        if self.config.strategy == "page":
            return self._split_pages(document, document_version=document_version)
        if self.config.strategy == "heading":
            return self._split_headings(document, document_version=document_version)
        if self.config.strategy == "regex":
            return self._split_pattern(
                document,
                pattern=self.config.regex_pattern,
                document_version=document_version,
                split_label="regex",
            )
        if self.config.strategy == "separator":
            pattern = "|".join(
                re.escape(item) for item in self.config.separators if item
            )
            return self._split_pattern(
                document,
                pattern=pattern,
                document_version=document_version,
                split_label="separator",
                keep_delimiter=True,
            )

        chunks: list[KnowledgeChunk] = []
        buffer: list[ParsedBlock] = []
        buffer_chars = 0
        buffer_path: tuple[str, ...] = ()

        def flush() -> None:
            nonlocal buffer, buffer_chars, buffer_path
            if not buffer:
                return
            body = "\n\n".join(block.text.strip() for block in buffer if block.text.strip())
            if body:
                prefix = (
                    _heading_prefix(buffer_path)
                    if self.config.include_heading_prefix
                    else ""
                )
                for piece in _split_long_text(
                    prefix + body, self.config.max_chars, self.config.overlap_chars
                ):
                    # Never discard a short tail: legal clauses, codes and
                    # identifiers are often shorter than min_chars but matter.
                    if piece.strip():
                        chunks.append(
                            self._make_chunk(
                                document,
                                document_version,
                                len(chunks),
                                piece,
                                "text",
                                buffer_path,
                                tuple(block.anchor for block in buffer),
                                {"block_ids": [block.block_id for block in buffer]},
                            )
                        )
            buffer = []
            buffer_chars = 0
            buffer_path = ()

        for block in document.blocks:
            if block.kind == BlockType.HEADING:
                flush()
                continue
            if block.kind == BlockType.TABLE:
                flush()
                chunks.extend(
                    self._split_table(
                        document,
                        block,
                        document_version=document_version,
                        ordinal_start=len(chunks),
                    )
                )
                continue
            projected_prefix = (
                len(_heading_prefix(block.heading_path))
                if self.config.include_heading_prefix
                else 0
            )
            if buffer and (
                block.heading_path != buffer_path
                or buffer_chars + len(block.text) + 2 + projected_prefix
                > self.config.max_chars
            ):
                flush()
            if not buffer:
                buffer_path = block.heading_path
                buffer_chars = projected_prefix
            buffer.append(block)
            buffer_chars += len(block.text) + 2
        flush()

        # A document containing only headings still needs searchable content.
        if not chunks:
            heading_text = "\n".join(
                block.text for block in document.blocks if block.kind == BlockType.HEADING
            ).strip()
            if heading_text:
                chunks.append(
                    self._make_chunk(
                        document,
                        document_version,
                        0,
                        heading_text,
                        "text",
                        (),
                        tuple(block.anchor for block in document.blocks),
                        {"block_ids": [block.block_id for block in document.blocks]},
                    )
                )
        return tuple(chunks)

    def _all_text(self, document: ParsedDocument) -> str:
        return "\n\n".join(block.text.strip() for block in document.blocks if block.text.strip())

    def _chunks_from_texts(
        self,
        document: ParsedDocument,
        texts: Sequence[tuple[str, tuple[SourceAnchor, ...], Mapping[str, Any]]],
        *,
        document_version: str,
        content_type: str = "text",
    ) -> tuple[KnowledgeChunk, ...]:
        chunks: list[KnowledgeChunk] = []
        for text, anchors, metadata in texts:
            for piece in _split_long_text(
                text, self.config.max_chars, self.config.overlap_chars
            ):
                if piece.strip():
                    chunks.append(
                        self._make_chunk(
                            document,
                            document_version,
                            len(chunks),
                            piece.strip(),
                            content_type,
                            (),
                            anchors,
                            metadata,
                        )
                    )
        return tuple(chunks)

    def _split_flat(
        self, document: ParsedDocument, *, document_version: str
    ) -> tuple[KnowledgeChunk, ...]:
        text = self._all_text(document)
        return self._chunks_from_texts(
            document,
            [(text, tuple(block.anchor for block in document.blocks), {"strategy": "length"})],
            document_version=document_version,
        )

    def _split_pages(
        self, document: ParsedDocument, *, document_version: str
    ) -> tuple[KnowledgeChunk, ...]:
        pages: dict[int, list[ParsedBlock]] = {}
        for block in document.blocks:
            if block.anchor.page_number is not None:
                pages.setdefault(block.anchor.page_number, []).append(block)
        if not pages:
            # Formats without stable page anchors fall back to structure-aware splitting.
            fallback = StructureAwareChunker(
                ChunkConfig(
                    strategy="smart",
                    max_chars=self.config.max_chars,
                    overlap_chars=self.config.overlap_chars,
                    min_chars=self.config.min_chars,
                    table_rows_per_chunk=self.config.table_rows_per_chunk,
                    include_heading_prefix=self.config.include_heading_prefix,
                )
            )
            return fallback.split(document, document_version=document_version)
        texts = []
        for page_number in sorted(pages):
            blocks = pages[page_number]
            content = "\n\n".join(block.text.strip() for block in blocks if block.text.strip())
            texts.append(
                (
                    content,
                    tuple(block.anchor for block in blocks),
                    {"strategy": "page", "page_number": page_number},
                )
            )
        return self._chunks_from_texts(
            document, texts, document_version=document_version
        )

    def _split_headings(
        self, document: ParsedDocument, *, document_version: str
    ) -> tuple[KnowledgeChunk, ...]:
        sections: list[tuple[tuple[str, ...], list[ParsedBlock]]] = []
        current_path: tuple[str, ...] = ()
        current: list[ParsedBlock] = []
        for block in document.blocks:
            if block.kind == BlockType.HEADING:
                if current:
                    sections.append((current_path, current))
                    current = []
                current_path = block.heading_path or (block.text.strip(),)
                continue
            if block.heading_path and block.heading_path != current_path and current:
                sections.append((current_path, current))
                current = []
            if block.heading_path:
                current_path = block.heading_path
            current.append(block)
        if current:
            sections.append((current_path, current))
        texts = []
        for heading_path, blocks in sections:
            body = "\n\n".join(block.text.strip() for block in blocks if block.text.strip())
            prefix = _heading_prefix(heading_path) if self.config.include_heading_prefix else ""
            texts.append(
                (
                    prefix + body,
                    tuple(block.anchor for block in blocks),
                    {"strategy": "heading", "heading_path": list(heading_path)},
                )
            )
        return self._chunks_from_texts(
            document, texts, document_version=document_version
        )

    def _split_pattern(
        self,
        document: ParsedDocument,
        *,
        pattern: str,
        document_version: str,
        split_label: str,
        keep_delimiter: bool = False,
    ) -> tuple[KnowledgeChunk, ...]:
        text = self._all_text(document)
        if not text:
            return ()
        if keep_delimiter:
            raw_parts = re.split(f"({pattern})", text)
            units = [
                raw_parts[index] + (raw_parts[index + 1] if index + 1 < len(raw_parts) else "")
                for index in range(0, len(raw_parts), 2)
                if raw_parts[index].strip()
            ]
        else:
            units = [item for item in re.split(pattern, text) if item.strip()]
        packed: list[str] = []
        current = ""
        for unit in units:
            candidate = f"{current}{unit}" if keep_delimiter else f"{current}\n{unit}".strip()
            if current and len(candidate) > self.config.max_chars:
                packed.append(current.strip())
                current = unit
            else:
                current = candidate
        if current.strip():
            packed.append(current.strip())
        anchors = tuple(block.anchor for block in document.blocks)
        return self._chunks_from_texts(
            document,
            [(item, anchors, {"strategy": split_label}) for item in packed],
            document_version=document_version,
        )

    def _split_table(
        self,
        document: ParsedDocument,
        block: ParsedBlock,
        *,
        document_version: str,
        ordinal_start: int,
    ) -> list[KnowledgeChunk]:
        headers = list(block.structured_data.get("headers") or [])
        rows = list(block.structured_data.get("rows") or [])
        if not headers or not rows:
            return [
                self._make_chunk(
                    document,
                    document_version,
                    ordinal_start,
                    block.text,
                    "table",
                    block.heading_path,
                    (block.anchor,),
                    {"block_ids": [block.block_id]},
                )
            ]
        groups: list[list[Sequence[Any]]] = []
        current: list[Sequence[Any]] = []
        for row in rows:
            candidate = current + [row]
            candidate_text = _table_markdown(headers, candidate)
            if current and (
                len(current) >= self.config.table_rows_per_chunk
                or len(candidate_text) > self.config.max_chars
            ):
                groups.append(current)
                current = [row]
            else:
                current = candidate
        if current:
            groups.append(current)
        chunks: list[KnowledgeChunk] = []
        row_cursor = block.anchor.row_start or 1
        for group in groups:
            content = _table_markdown(headers, group)
            anchor = SourceAnchor(
                page_number=block.anchor.page_number,
                bbox=block.anchor.bbox,
                sheet_name=block.anchor.sheet_name,
                row_start=row_cursor,
                row_end=row_cursor + len(group) - 1,
                media_name=block.anchor.media_name,
            )
            chunks.append(
                self._make_chunk(
                    document,
                    document_version,
                    ordinal_start + len(chunks),
                    content,
                    "table",
                    block.heading_path,
                    (anchor,),
                    {
                        "block_ids": [block.block_id],
                        "headers": headers,
                        "row_count": len(group),
                    },
                )
            )
            row_cursor += len(group)
        return chunks

    def _make_chunk(
        self,
        document: ParsedDocument,
        document_version: str,
        ordinal: int,
        content: str,
        content_type: str,
        heading_path: tuple[str, ...],
        anchors: tuple[SourceAnchor, ...],
        metadata: Mapping[str, Any],
    ) -> KnowledgeChunk:
        chunk_id, content_hash = _chunk_id(
            document.document_id, document_version, ordinal, content
        )
        return KnowledgeChunk(
            chunk_id,
            document.document_id,
            document_version,
            document.filename,
            content,
            content_type,
            estimate_tokens(content),
            heading_path,
            anchors,
            content_hash,
            {
                **dict(metadata),
                "parser": document.parser,
                "chunker_version": self.version,
                "document_sha256": document.sha256,
            },
        )
