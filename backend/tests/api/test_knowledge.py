from hashlib import sha256
import json

from sqlalchemy.orm import Session
from app.core.enums import DocumentStatus
from app.models import Document


def _create_knowledge_base(client, headers, name="产品知识库") -> dict:
    response = client.post(
        "/api/v1/knowledge-bases",
        headers=headers,
        json={"name": name, "description": "产品白皮书与实施手册"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_knowledge_base_reports_failed_documents(client, manager_headers) -> None:
    kb = _create_knowledge_base(client, manager_headers, '失败状态统计')
    with Session(client.app.state.db_engine) as db:
        db.add(Document(knowledge_base_id=kb['id'], filename='failed.md', extension='.md', mime_type='text/markdown', size_bytes=1, storage_key='failed.md', sha256='a' * 64, status=DocumentStatus.FAILED))
        db.commit()
    response = client.get(f"/api/v1/knowledge-bases/{kb['id']}", headers=manager_headers)
    assert response.status_code == 200
    assert response.json()['failed_document_count'] == 1


def test_file_chunk_configs_are_independent_of_future_defaults(client, manager_headers) -> None:
    kb = _create_knowledge_base(client, manager_headers, '文件切块配置')
    endpoint = f"/api/v1/knowledge-bases/{kb['id']}/documents"
    configs = [{'strategy': 'length', 'max_chars': 100, 'overlap_chars': 0}, {'strategy': 'length', 'max_chars': 500, 'overlap_chars': 0}]
    response = client.post(endpoint, headers=manager_headers, data={'chunk_configs': json.dumps(configs)}, files=[('files', ('a.md', ('甲文档内容。' * 120).encode(), 'text/markdown')), ('files', ('b.md', ('乙文档内容。' * 120).encode(), 'text/markdown'))])
    assert response.status_code == 201, response.text
    first, second = response.json()
    assert first['source_metadata']['chunk_config']['max_chars'] == 100
    assert second['source_metadata']['chunk_config']['max_chars'] == 500
    assert first['chunk_count'] > second['chunk_count']
    changed = client.patch(f"/api/v1/knowledge-bases/{kb['id']}", headers=manager_headers, json={'parse_config': {'strategy': 'length', 'max_chars': 300, 'overlap_chars': 0}})
    assert changed.status_code == 200
    rebuilt = client.post(f"/api/v1/knowledge-bases/{kb['id']}/documents/rebuild", headers=manager_headers)
    assert rebuilt.status_code == 200
    by_id = {doc['id']: doc for doc in rebuilt.json()}
    assert by_id[first['id']]['source_metadata']['chunk_config']['max_chars'] == 100
    updated = client.put(f"/api/v1/documents/{first['id']}/chunk-config", headers=manager_headers, json={'chunk_config': {'strategy': 'length', 'max_chars': 400, 'overlap_chars': 0}})
    assert updated.status_code == 200, updated.text
    assert updated.json()['source_metadata']['chunk_config']['max_chars'] == 400
    assert client.get(f"/api/v1/documents/{second['id']}").json()['source_metadata']['chunk_config']['max_chars'] == 500


def test_chunk_preview_does_not_import_or_index_the_file(client, manager_headers) -> None:
    kb = _create_knowledge_base(client, manager_headers, '预览测试')
    response = client.post(f"/api/v1/knowledge-bases/{kb['id']}/documents/preview", headers=manager_headers, data={'chunk_config': json.dumps({'strategy': 'length', 'max_chars': 100, 'overlap_chars': 0})}, files={'file': ('preview.md', ('需要预览的正文。' * 80).encode(), 'text/markdown')})
    assert response.status_code == 200, response.text
    assert response.json()['total'] > 1
    assert response.json()['items'][0]['content']
    assert client.get(f"/api/v1/knowledge-bases/{kb['id']}/documents").json()['total'] == 0


def test_table_rows_preview_and_import_are_consistent(client, manager_headers) -> None:
    kb = _create_knowledge_base(client, manager_headers, '表格按行')
    endpoint = f"/api/v1/knowledge-bases/{kb['id']}/documents"
    data = '产品,价格\n设备甲,100\n设备乙,200\n'.encode()
    config = {'strategy': 'table_rows', 'max_chars': 1200, 'overlap_chars': 0, 'table_rows_per_chunk': 1}
    preview = client.post(f'{endpoint}/preview', headers=manager_headers, data={'chunk_config': json.dumps(config)}, files={'file': ('价格.csv', data, 'text/csv')})
    assert preview.status_code == 200, preview.text
    assert preview.json()['total'] == 2
    grouped_config = {**config, 'table_rows_per_chunk': 2}
    grouped = client.post(f'{endpoint}/preview', headers=manager_headers, data={'chunk_config': json.dumps(grouped_config)}, files={'file': ('价格.csv', data, 'text/csv')})
    assert grouped.status_code == 200, grouped.text
    assert grouped.json()['total'] == 1
    uploaded = client.post(endpoint, headers=manager_headers, data={'chunk_configs': json.dumps([config])}, files={'files': ('价格.csv', data, 'text/csv')})
    assert uploaded.status_code == 201, uploaded.text
    document = uploaded.json()[0]
    assert document['source_metadata']['chunk_config']['strategy'] == 'table_rows'
    chunks = client.get(f"/api/v1/documents/{document['id']}/chunks").json()['items']
    tables = [chunk for chunk in chunks if chunk['content_type'] == 'table']
    assert len(tables) == 2
    assert all('产品' in chunk['content'] and '价格' in chunk['content'] for chunk in tables)
    listed = client.get(f"/api/v1/knowledge-bases/{kb['id']}/chunks", params={'q': '设备甲'})
    assert listed.status_code == 200
    assert listed.json()['total'] >= 1
    assert all('设备甲' in item['content'] for item in listed.json()['items'])
    other = _create_knowledge_base(client, manager_headers, '另一个知识库')
    assert client.get(f"/api/v1/knowledge-bases/{other['id']}/chunks").json()['total'] == 0


def test_parent_child_preview_and_persisted_context(client, manager_headers) -> None:
    kb = _create_knowledge_base(client, manager_headers, '父子切块')
    endpoint = f"/api/v1/knowledge-bases/{kb['id']}/documents"
    text = '# 服务制度\n\n' + ('标准服务响应时间为三小时。' * 55)
    config = {'strategy': 'parent_child', 'max_chars': 800, 'overlap_chars': 0}
    preview = client.post(f'{endpoint}/preview', headers=manager_headers, data={'chunk_config': json.dumps(config)}, files={'file': ('服务.md', text.encode(), 'text/markdown')})
    assert preview.status_code == 200, preview.text
    item = preview.json()['items'][0]
    assert len(item['parent_content']) > len(item['content'])
    uploaded = client.post(endpoint, headers=manager_headers, data={'chunk_configs': json.dumps([config])}, files={'files': ('服务.md', text.encode(), 'text/markdown')})
    assert uploaded.status_code == 201, uploaded.text
    document = uploaded.json()[0]
    chunks = client.get(f"/api/v1/documents/{document['id']}/chunks").json()['items']
    children = [chunk for chunk in chunks if chunk['locator'].get('parent_id')]
    assert len(children) >= 2
    assert len(children[0]['locator']['parent_content']) > len(children[0]['content'])


def test_knowledge_base_crud_and_role_policy(client, manager_headers) -> None:
    forbidden = client.post("/api/v1/knowledge-bases", json={"name": "不应创建"})
    assert forbidden.status_code == 403

    created = _create_knowledge_base(client, manager_headers)
    assert created["document_count"] == 0
    assert created["chunk_count"] == 0

    duplicate = client.post(
        "/api/v1/knowledge-bases",
        headers=manager_headers,
        json={"name": "产品知识库"},
    )
    assert duplicate.status_code == 409

    listed = client.get("/api/v1/knowledge-bases?q=产品").json()
    assert listed["total"] == 1
    assert listed["items"][0]["id"] == created["id"]

    updated = client.patch(
        f"/api/v1/knowledge-bases/{created['id']}",
        headers=manager_headers,
        json={"description": "已更新", "retrieval_config": {"top_k": 8}},
    )
    assert updated.status_code == 200
    assert updated.json()["retrieval_config"] == {"top_k": 8}

    deleted = client.delete(
        f"/api/v1/knowledge-bases/{created['id']}", headers=manager_headers
    )
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/knowledge-bases/{created['id']}").status_code == 404


def test_document_and_chunk_crud_updates_counts(client, manager_headers) -> None:
    knowledge_base = _create_knowledge_base(client, manager_headers)
    body = b"single server deployment with scalable services"
    document_response = client.post(
        f"/api/v1/knowledge-bases/{knowledge_base['id']}/documents",
        headers=manager_headers,
        json={
            "filename": "产品白皮书.md",
            "extension": ".md",
            "mime_type": "text/markdown",
            "size_bytes": len(body),
            "sha256": sha256(body).hexdigest(),
        },
    )
    assert document_response.status_code == 201, document_response.text
    document = document_response.json()
    assert not document["storage_key"].startswith("/")

    chunk_response = client.post(
        f"/api/v1/documents/{document['id']}/chunks",
        headers=manager_headers,
        json={
            "ordinal": 0,
            "content": "系统支持单机部署，并为后续服务拆分保留边界。",
            "token_count": 22,
            "title_path": ["部署方案"],
            "locator": {"block_id": "block-1", "page": 3},
        },
    )
    assert chunk_response.status_code == 201, chunk_response.text
    chunk = chunk_response.json()
    assert len(chunk["content_hash"]) == 64

    detail = client.get(f"/api/v1/knowledge-bases/{knowledge_base['id']}").json()
    assert detail["document_count"] == 1
    assert detail["chunk_count"] == 1

    patched = client.patch(
        f"/api/v1/chunks/{chunk['id']}",
        headers=manager_headers,
        json={"content": "更新后的片段内容"},
    )
    assert patched.status_code == 200
    assert patched.json()["content_hash"] != chunk["content_hash"]

    duplicate = client.post(
        f"/api/v1/knowledge-bases/{knowledge_base['id']}/documents",
        headers=manager_headers,
        json={
            "filename": "重复.md",
            "extension": ".md",
            "mime_type": "text/markdown",
            "size_bytes": len(body),
            "sha256": sha256(body).hexdigest(),
        },
    )
    assert duplicate.status_code == 409

    assert client.delete(
        f"/api/v1/documents/{document['id']}", headers=manager_headers
    ).status_code == 204
    detail = client.get(f"/api/v1/knowledge-bases/{knowledge_base['id']}").json()
    assert detail["document_count"] == 0
    assert detail["chunk_count"] == 0

