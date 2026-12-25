from app.services.agent_index import make_agent_chunk_config, prepare_agent_chunks
from app.services.document_types import BlockType, DocumentFormat, ParsedBlock, ParsedDocument


def test_agent_index_versions_keep_chunk_ids_separate() -> None:
    document = ParsedDocument(
        document_id="document-1",
        filename="handbook.md",
        document_format=DocumentFormat.MARKDOWN,
        mime_type="text/markdown",
        sha256="sha",
        blocks=(ParsedBlock(block_id="p1", kind=BlockType.PARAGRAPH, text="测试文档内容。" * 60),),
    )
    config = make_agent_chunk_config({"strategy": "length", "max_chars": 100, "overlap_chars": 10})
    first = prepare_agent_chunks(document, config, index_version="agent-a:1")
    second = prepare_agent_chunks(document, config, index_version="agent-b:1")
    assert len(first) > 1
    assert [chunk.content for chunk in first] == [chunk.content for chunk in second]
    assert {chunk.chunk_id for chunk in first}.isdisjoint(chunk.chunk_id for chunk in second)
