import hashlib
import json
from dataclasses import asdict
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, Request, Response, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from starlette.datastructures import UploadFile

from app.api.dependencies import AppSettings, DBSession, ManagerRole, get_or_404
from app.core.enums import (
    DocumentStatus,
    ModelCapability,
    TaskStatus,
    TaskType,
)
from app.db.base import utc_now
from app.models import Chunk, Document, KnowledgeBase, TaskRecord
from app.schemas.entities import (
    DocumentCreate,
    DocumentChunkConfigUpdate,
    DocumentMetadataUpdate,
    DocumentOut,
    DocumentUpdate,
    Page,
    _validate_parse_config,
)
from app.services.chunking import ChunkConfig, StructureAwareChunker, estimate_tokens
from app.services.document_detection import detect_document_bytes
from app.services.document_processing import DocumentProcessingService
from app.services.ingestion import KnowledgeIngestionService
from app.services.metadata_extraction import (
    DocumentMetadataExtractor,
    ExtractedDocumentMetadata,
)
from app.services.model_runtime import default_model_config, model_factory, model_spec
from app.services.vector_index import embedding_config as resolve_embedding_config, embedding_signature
from app.storage.local import LocalObjectStorage


router = APIRouter(tags=["documents"])


@router.get("/knowledge-bases/{knowledge_base_id}/documents", response_model=Page[DocumentOut])
def list_documents(
    knowledge_base_id: str,
    db: DBSession,
    status_filter: Annotated[DocumentStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[DocumentOut]:
    get_or_404(db, KnowledgeBase, knowledge_base_id, "知识库")
    filters = [Document.knowledge_base_id == knowledge_base_id]
    if status_filter:
        filters.append(Document.status == status_filter)
    items = db.scalars(
        select(Document)
        .where(*filters)
        .order_by(Document.updated_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    total = db.scalar(select(func.count(Document.id)).where(*filters)) or 0
    return Page(items=list(items), total=total, limit=limit, offset=offset)


@router.post(
    "/knowledge-bases/{knowledge_base_id}/documents/preview",
    tags=["documents"],
)
async def preview_document_chunks(
    knowledge_base_id: str, request: Request, db: DBSession,
    settings: AppSettings, _: ManagerRole,
) -> dict:
    knowledge_base = get_or_404(db, KnowledgeBase, knowledge_base_id, "知识库")
    form = await request.form()
    upload = form.get("file")
    if not isinstance(upload, UploadFile):
        raise HTTPException(422, detail={"code": "FILE_REQUIRED", "message": "请选择需要预览的文件。"})
    try:
        raw = json.loads(str(form.get("chunk_config", "{}")))
        if not isinstance(raw, dict):
            raise ValueError("切块配置格式不正确")
        raw = _validate_parse_config(raw or dict(knowledge_base.parse_config or {})) or {}
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        raise HTTPException(422, detail={"code": "INVALID_CHUNK_CONFIG", "message": str(exc)}) from exc
    data = await upload.read(settings.max_upload_mb * 1024 * 1024 + 1)
    if not data or len(data) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(422, detail={"code": "INVALID_FILE_SIZE", "message": "文件为空或超过允许的大小。"})
    try:
        ocr_config = default_model_config(db, ModelCapability.OCR)
        ocr = model_factory(settings).create_ocr(model_spec(ocr_config, ModelCapability.OCR, settings)) if (ocr_config and ocr_config.encrypted_api_key) or settings.allow_mock_models else None
        parsed = await DocumentProcessingService(ocr_model=ocr, prefer_docling=False).process_bytes(data, filename=Path(upload.filename or "upload").name)
        config = ChunkConfig(strategy=raw.get("strategy", "smart"), max_chars=int(raw.get("max_chars", 1200)), overlap_chars=int(raw.get("overlap_chars", 120)), table_rows_per_chunk=int(raw.get("table_rows_per_chunk", 20)), include_heading_prefix=bool(raw.get("include_heading_prefix", True)), regex_pattern=raw.get("regex_pattern", r"\n{2,}"), separators=tuple(raw.get("separators", ["。", "！", "？", "\n"])))
        chunks = StructureAwareChunker(config).split(parsed)
    except Exception as exc:
        raise HTTPException(422, detail={"code": "PREVIEW_FAILED", "message": f"无法预览文档：{str(exc)}"}) from exc
    lengths = [len(chunk.content) for chunk in chunks]
    return {"filename": parsed.filename, "total": len(chunks), "average_chars": round(sum(lengths) / len(lengths)) if lengths else 0, "max_chars": max(lengths, default=0), "warnings": list(parsed.warnings), "items": [{"content": chunk.content, "token_count": chunk.token_count, "heading_path": list(chunk.heading_path), "parent_content": chunk.metadata.get("parent_content")} for chunk in chunks[:20]]}


@router.post(
    "/knowledge-bases/{knowledge_base_id}/documents",
    response_model=DocumentOut | list[DocumentOut],
    status_code=status.HTTP_201_CREATED,
)
async def create_document(
    knowledge_base_id: str,
    request: Request,
    db: DBSession,
    settings: AppSettings,
    _: ManagerRole,
) -> Document | list[Document]:
    knowledge_base = get_or_404(db, KnowledgeBase, knowledge_base_id, "知识库")
    content_type = request.headers.get("content-type", "")
    if "multipart/form-data" in content_type:
        form = await request.form()
        files = [item for item in form.getlist("files") if isinstance(item, UploadFile)]
        if not files:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={"code": "FILES_REQUIRED", "message": "请至少选择一个文件。"},
            )
        try:
            supplied_configs = json.loads(str(form.get("chunk_configs", "[]")))
            if not isinstance(supplied_configs, list) or (supplied_configs and len(supplied_configs) != len(files)):
                raise ValueError("切块配置数量须与文件数量一致")
            configs = [_validate_parse_config(dict(config or knowledge_base.parse_config or {})) for config in (supplied_configs or [{} for _ in files])]
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            raise HTTPException(status_code=422, detail={"code": "INVALID_CHUNK_CONFIG", "message": str(exc)}) from exc
        created: list[Document] = []
        for upload, chunk_config in zip(files, configs, strict=True):
            data = await upload.read()
            created.append(
                await _store_and_process_upload(
                    db=db,
                    settings=settings,
                    knowledge_base_id=knowledge_base_id,
                    filename=Path(upload.filename or "upload").name,
                    data=data,
                    chunk_config=chunk_config or {},
                )
            )
        return created

    try:
        payload = DocumentCreate.model_validate(await request.json())
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "INVALID_DOCUMENT", "message": "文档元数据不完整。"},
        ) from exc
    values = payload.model_dump()
    if not values["storage_key"]:
        values["storage_key"] = f"documents/{knowledge_base_id}/{uuid4()}/{payload.filename}"
    entity = Document(knowledge_base_id=knowledge_base_id, **values)
    db.add(entity)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "DUPLICATE_DOCUMENT", "message": "该知识库中已导入内容相同的文件。"},
        ) from exc
    db.refresh(entity)
    return entity


async def _store_and_process_upload(
    *,
    db: DBSession,
    settings: AppSettings,
    knowledge_base_id: str,
    filename: str,
    data: bytes,
    chunk_config: dict,
) -> Document:
    if not data:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "EMPTY_FILE", "message": f"{filename} 是空文件。"},
        )
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail={
                "code": "FILE_TOO_LARGE",
                "message": f"{filename} 超过 {settings.max_upload_mb} MB 限制。",
            },
        )
    try:
        detected = detect_document_bytes(data, filename)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail={"code": "UNSUPPORTED_DOCUMENT", "message": str(exc)},
        ) from exc

    storage = LocalObjectStorage(settings.storage_root)
    storage_key = f"documents/{knowledge_base_id}/{uuid4()}/{filename}"
    stored = storage.put(storage_key, BytesIO(data))
    entity = Document(
        knowledge_base_id=knowledge_base_id,
        filename=filename,
        extension=Path(filename).suffix.lower(),
        mime_type=detected.mime_type,
        size_bytes=stored.size_bytes,
        storage_key=stored.key,
        sha256=stored.sha256,
        status=DocumentStatus.PARSING,
        progress=10,
        source_metadata={"chunk_config": chunk_config},
    )
    task = TaskRecord(
        task_type=TaskType.DOCUMENT_IMPORT,
        status=TaskStatus.RUNNING,
        knowledge_base_id=knowledge_base_id,
        document=entity,
        stage="parsing",
        progress=10,
        started_at=utc_now(),
        payload={"filename": filename},
    )
    db.add_all([entity, task])
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        storage.delete(storage_key)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "DUPLICATE_DOCUMENT", "message": "该知识库中已导入内容相同的文件。"},
        ) from exc

    return await _process_document(
        db=db,
        settings=settings,
        entity=entity,
        task=task,
        data=data,
    )


def _chunk_config(db: DBSession, knowledge_base_id: str, document: Document | None = None) -> ChunkConfig:
    knowledge_base = get_or_404(db, KnowledgeBase, knowledge_base_id, "知识库")
    raw = dict((document.source_metadata or {}).get("chunk_config", knowledge_base.parse_config or {}) if document else knowledge_base.parse_config or {})
    max_chars = max(100, min(6000, int(raw.get("max_chars", 1200))))
    overlap_chars = max(0, min(max_chars - 1, int(raw.get("overlap_chars", 120))))
    separators = tuple(
        str(item)[:20]
        for item in (raw.get("separators") or ["。", "！", "？", "\n"])
        if str(item)
    )
    return ChunkConfig(
        strategy=str(raw.get("strategy") or "smart"),
        max_chars=max_chars,
        overlap_chars=overlap_chars,
        min_chars=max(1, min(500, int(raw.get("min_chars", 20)))),
        table_rows_per_chunk=max(1, min(200, int(raw.get("table_rows_per_chunk", 20)))),
        include_heading_prefix=bool(raw.get("include_heading_prefix", True)),
        regex_pattern=str(raw.get("regex_pattern") or r"\n{2,}")[:200],
        separators=separators,
    )


async def _process_document(
    *,
    db: DBSession,
    settings: AppSettings,
    entity: Document,
    task: TaskRecord,
    data: bytes,
) -> Document:
    try:
        factory = model_factory(settings)
        kb = get_or_404(db, KnowledgeBase, entity.knowledge_base_id, "知识库")
        embedding_config = resolve_embedding_config(db, kb)
        llm_config = default_model_config(db, ModelCapability.LLM)
        ocr_config = default_model_config(db, ModelCapability.OCR)
        embedding = factory.create_embedding(
            model_spec(embedding_config, ModelCapability.EMBEDDING, settings)
        )
        ocr = factory.create_ocr(model_spec(ocr_config, ModelCapability.OCR, settings)) if (ocr_config and ocr_config.encrypted_api_key) or settings.allow_mock_models else None
        metadata_chat = factory.create_chat(model_spec(llm_config, ModelCapability.LLM, settings)) if (llm_config and llm_config.encrypted_api_key) or settings.allow_mock_models else None
        ingestion = KnowledgeIngestionService(
            document_processor=DocumentProcessingService(
                ocr_model=ocr,
                prefer_docling=False,
            ),
            chunker=StructureAwareChunker(_chunk_config(db, entity.knowledge_base_id, entity)),
            embedding_model=embedding,
        )
        entity.status = DocumentStatus.CHUNKING
        entity.progress = 35
        task.stage = "chunking"
        task.progress = 35
        artifact = await ingestion.process_bytes(
            data,
            filename=entity.filename,
            document_id=entity.id,
        )
        if not artifact.chunks:
            raise ValueError("文档没有提取出可索引的内容；扫描件或图片请先配置云端 OCR。")
        business_metadata = await DocumentMetadataExtractor(metadata_chat).extract(
            artifact.document
        )
        entity.status = DocumentStatus.INDEXING
        entity.progress = 80
        task.stage = "indexing"
        task.progress = 80
        db.query(Chunk).filter(Chunk.document_id == entity.id).delete(synchronize_session=False)
        signature = embedding_signature(embedding_config)
        for ordinal, (chunk, vector) in enumerate(zip(artifact.chunks, artifact.vectors, strict=True)):
            db.add(
                Chunk(
                    id=chunk.chunk_id,
                    knowledge_base_id=entity.knowledge_base_id,
                    document_id=entity.id,
                    ordinal=ordinal,
                    content_type=chunk.content_type,
                    content=chunk.content,
                    token_count=chunk.token_count,
                    title_path=list(chunk.heading_path),
                    locator={"anchors": [asdict(anchor) for anchor in chunk.anchors], **({"parent_id": chunk.metadata["parent_id"], "parent_content": chunk.metadata["parent_content"]} if chunk.metadata.get("parent_id") else {})},
                    content_hash=chunk.content_hash,
                    embedding=list(vector),
                    embedding_signature=signature,
                    embedding_content_hash=chunk.content_hash,
                    parser_version=artifact.document.parser,
                    chunker_version=str(chunk.metadata.get("chunker_version") or "structure-v1"),
                )
            )
        db.add(
            _metadata_chunk(
                entity,
                business_metadata,
                ordinal=len(artifact.chunks),
                parser_version=artifact.document.parser,
            )
        )
        entity.chunk_count = len(artifact.chunks) + 1
        entity.source_metadata = {
            **dict(entity.source_metadata or {}),
            "parser": artifact.document.parser,
            "warnings": list(artifact.document.warnings),
            "embedding_model": artifact.embedding_model,
            "embedding_dimension": artifact.vector_dimension,
            "business_metadata": business_metadata.to_dict(),
        }
        entity.status = DocumentStatus.READY
        entity.progress = 100
        task.status = TaskStatus.SUCCEEDED
        task.stage = "completed"
        task.progress = 100
        task.finished_at = utc_now()
        db.commit()
    except Exception as exc:
        entity.status = DocumentStatus.FAILED
        entity.error_message = str(exc)
        task.status = TaskStatus.FAILED
        task.error_message = str(exc)
        task.finished_at = utc_now()
        db.commit()
    db.refresh(entity)
    return entity


def _metadata_chunk(
    document: Document,
    metadata: ExtractedDocumentMetadata,
    *,
    ordinal: int,
    parser_version: str | None = None,
) -> Chunk:
    content = metadata.to_index_text(document.filename)
    content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
    chunk_id = hashlib.sha256(
        f"{document.id}:metadata:{content_hash}".encode("utf-8")
    ).hexdigest()[:32]
    return Chunk(
        id=chunk_id,
        knowledge_base_id=document.knowledge_base_id,
        document_id=document.id,
        ordinal=ordinal,
        content_type="metadata",
        content=content,
        token_count=estimate_tokens(content),
        title_path=["文档元数据"],
        locator={"metadata": True},
        content_hash=content_hash,
        parser_version=parser_version,
        chunker_version="metadata-v1",
    )


def _replace_metadata_chunk(
    db: DBSession,
    document: Document,
    metadata: ExtractedDocumentMetadata,
) -> None:
    existing = db.scalar(
        select(Chunk).where(
            Chunk.document_id == document.id,
            Chunk.content_type == "metadata",
        )
    )
    if existing:
        content = metadata.to_index_text(document.filename)
        existing.content = content
        existing.content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
        existing.token_count = estimate_tokens(content)
        existing.locator = {"metadata": True}
        existing.title_path = ["文档元数据"]
        return
    max_ordinal = db.scalar(
        select(func.max(Chunk.ordinal)).where(Chunk.document_id == document.id)
    )
    next_ordinal = 0 if max_ordinal is None else max_ordinal + 1
    db.add(_metadata_chunk(document, metadata, ordinal=next_ordinal))
    document.chunk_count += 1


@router.post(
    "/knowledge-bases/{knowledge_base_id}/documents/{document_id}/retry",
    response_model=DocumentOut,
)
async def retry_document(
    knowledge_base_id: str,
    document_id: str,
    db: DBSession,
    settings: AppSettings,
    _: ManagerRole,
) -> Document:
    entity = get_or_404(db, Document, document_id, "文档")
    if entity.knowledge_base_id != knowledge_base_id:
        raise HTTPException(status_code=404, detail="文档不存在或已删除。")
    storage = LocalObjectStorage(settings.storage_root)
    with storage.open(entity.storage_key) as source:
        data = source.read()
    entity.status = DocumentStatus.PARSING
    entity.progress = 10
    entity.error_message = None
    task = TaskRecord(
        task_type=TaskType.DOCUMENT_REPROCESS,
        status=TaskStatus.RUNNING,
        knowledge_base_id=knowledge_base_id,
        document_id=entity.id,
        stage="parsing",
        progress=10,
        started_at=utc_now(),
        payload={"filename": entity.filename},
    )
    db.add(task)
    db.flush()
    return await _process_document(
        db=db,
        settings=settings,
        entity=entity,
        task=task,
        data=data,
    )


@router.put("/documents/{document_id}/chunk-config", response_model=DocumentOut)
async def update_document_chunk_config(
    document_id: str, payload: DocumentChunkConfigUpdate, db: DBSession,
    settings: AppSettings, _: ManagerRole,
) -> Document:
    entity = get_or_404(db, Document, document_id, "文档")
    previous_metadata = dict(entity.source_metadata or {})
    previous_status = entity.status
    previous_progress = entity.progress
    try:
        with LocalObjectStorage(settings.storage_root).open(entity.storage_key) as source:
            data = source.read()
    except OSError as exc:
        raise HTTPException(status_code=503, detail={"code": "DOCUMENT_UNAVAILABLE", "message": "原文件无法读取，原有切块未修改。"}) from exc
    entity.source_metadata = {**previous_metadata, "chunk_config": payload.chunk_config}
    task = TaskRecord(task_type=TaskType.DOCUMENT_REPROCESS, status=TaskStatus.RUNNING,
                      knowledge_base_id=entity.knowledge_base_id, document_id=entity.id,
                      stage="parsing", progress=10, started_at=utc_now(), payload={"filename": entity.filename})
    db.add(task)
    db.flush()
    result = await _process_document(db=db, settings=settings, entity=entity, task=task, data=data)
    if result.status == DocumentStatus.FAILED:
        error = result.error_message
        result.source_metadata = previous_metadata
        result.status = previous_status
        result.progress = previous_progress
        result.error_message = None
        db.commit()
        raise HTTPException(status_code=503, detail={"code": "DOCUMENT_REPROCESS_FAILED", "message": "重新处理失败，原有切块配置保持不变。", "reason": error})
    return result


@router.post(
    "/knowledge-bases/{knowledge_base_id}/documents/rebuild",
    response_model=list[DocumentOut],
)
async def rebuild_documents(
    knowledge_base_id: str,
    db: DBSession,
    settings: AppSettings,
    _: ManagerRole,
) -> list[Document]:
    knowledge_base = get_or_404(db, KnowledgeBase, knowledge_base_id, "知识库")
    documents = list(
        db.scalars(
            select(Document)
            .where(Document.knowledge_base_id == knowledge_base_id)
            .order_by(Document.created_at)
        ).all()
    )
    storage = LocalObjectStorage(settings.storage_root)
    rebuilt: list[Document] = []
    for entity in documents:
        with storage.open(entity.storage_key) as source:
            data = source.read()
        entity.status = DocumentStatus.PARSING
        entity.progress = 10
        entity.error_message = None
        task = TaskRecord(
            task_type=TaskType.INDEX_REBUILD,
            status=TaskStatus.RUNNING,
            knowledge_base_id=knowledge_base_id,
            document_id=entity.id,
            stage="parsing",
            progress=10,
            started_at=utc_now(),
            payload={"filename": entity.filename},
        )
        db.add(task)
        db.flush()
        rebuilt.append(
            await _process_document(
                db=db,
                settings=settings,
                entity=entity,
                task=task,
                data=data,
            )
        )
    knowledge_base.active_index_version += 1
    db.commit()
    return rebuilt


@router.get("/documents/{document_id}", response_model=DocumentOut)
def get_document(document_id: str, db: DBSession) -> Document:
    return get_or_404(db, Document, document_id, "文档")


@router.get("/documents/{document_id}/content")
def download_document(
    document_id: str, db: DBSession, settings: AppSettings
) -> FileResponse:
    entity = get_or_404(db, Document, document_id, "文档")
    path = LocalObjectStorage(settings.storage_root).local_path(entity.storage_key)
    if not path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "FILE_NOT_FOUND", "message": "原文件不存在或尚未同步。"},
        )
    return FileResponse(path, media_type=entity.mime_type, filename=entity.filename)


@router.patch("/documents/{document_id}", response_model=DocumentOut)
def update_document(
    document_id: str, payload: DocumentUpdate, db: DBSession, _: ManagerRole
) -> Document:
    entity = get_or_404(db, Document, document_id, "文档")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(entity, field, value)
    db.commit()
    db.refresh(entity)
    return entity


@router.patch("/documents/{document_id}/metadata", response_model=DocumentOut)
def update_document_metadata(
    document_id: str,
    payload: DocumentMetadataUpdate,
    db: DBSession,
    _: ManagerRole,
) -> Document:
    entity = get_or_404(db, Document, document_id, "文档")
    values = payload.model_dump()
    values.update(
        {
            "extraction_method": "manual",
            "model": "",
            "extracted_at": datetime.now(UTC).isoformat(),
        }
    )
    metadata = ExtractedDocumentMetadata(
        time=tuple(values["time"]),
        version=values["version"],
        subjects=tuple(values["subjects"]),
        owners=tuple(values["owners"]),
        keywords=tuple(values["keywords"]),
        possible_questions=tuple(values["possible_questions"]),
        summary=values["summary"],
        extraction_method="manual",
        extracted_at=values["extracted_at"],
    )
    source_metadata = dict(entity.source_metadata or {})
    source_metadata["business_metadata"] = metadata.to_dict()
    entity.source_metadata = source_metadata
    _replace_metadata_chunk(db, entity, metadata)
    db.commit()
    db.refresh(entity)
    return entity


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: str, db: DBSession, _: ManagerRole) -> Response:
    entity = get_or_404(db, Document, document_id, "文档")
    db.delete(entity)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)

