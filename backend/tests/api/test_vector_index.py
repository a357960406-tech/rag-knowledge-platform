from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import Chunk
from app.providers.base import EmbeddingResponse


class SemanticEmbedding:
    provider = 'test'
    model = 'semantic-test'
    def __init__(self):
        self.calls = []
    async def embed(self, texts, *, input_type):
        self.calls.append((input_type, list(texts)))
        return EmbeddingResponse(tuple((1.0, 0.0) for _ in texts), self.model, 2)


def test_configured_embeddings_drive_semantic_recall_and_cache(client, manager_headers, monkeypatch):
    kb = client.post('/api/v1/knowledge-bases', headers=manager_headers, json={'name': '语义索引'}).json()
    upload = client.post(f"/api/v1/knowledge-bases/{kb['id']}/documents", headers=manager_headers, files={'files': ('规则.md', '员工车辆停放规则说明。'.encode(), 'text/markdown')})
    assert upload.json()[0]['status'] == 'ready'
    embedding = SemanticEmbedding()
    class Factory:
        def create_embedding(self, spec): return embedding
    monkeypatch.setattr('app.services.vector_index.model_factory', lambda settings: Factory())
    with Session(client.app.state.db_engine) as session:
        for chunk in session.scalars(select(Chunk)).all():
            chunk.embedding_signature = None
        session.commit()
    query = {'query': '免费泊车', 'rerank': False}
    url = f"/api/v1/knowledge-bases/{kb['id']}/search"
    first = client.post(url, json=query)
    assert first.status_code == 200, first.text
    assert any(row['file'] == '规则.md' for row in first.json()['items'])
    assert [kind for kind, _ in embedding.calls] == ['document', 'query']
    client.post(url, json=query)
    assert [kind for kind, _ in embedding.calls] == ['document', 'query', 'query']
    with Session(client.app.state.db_engine) as session:
        chunk_id = session.scalar(select(Chunk.id).where(Chunk.content_type != 'metadata'))
    assert client.patch('/api/v1/chunks/' + chunk_id, headers=manager_headers, json={'content': '更新后的停车规定'}).status_code == 200
    client.post(url, json=query)
    assert [kind for kind, _ in embedding.calls][-2:] == ['document', 'query']


def test_real_mode_does_not_use_mock_models(tmp_path):
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine
    from sqlalchemy.pool import StaticPool
    from app.core.config import Settings
    from app.main import create_app
    engine = create_engine('sqlite+pysqlite:///:memory:', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    app = create_app(settings=Settings(database_url='sqlite+pysqlite:///:memory:', secret_key='test', storage_root=str(tmp_path), allow_mock_models=False), db_engine=engine)
    with TestClient(app) as real_client:
        headers = {'X-Role': 'admin'}
        kb = real_client.post('/api/v1/knowledge-bases', headers=headers, json={'name': '实际运行'}).json()
        upload = real_client.post(f"/api/v1/knowledge-bases/{kb['id']}/documents", headers=headers, files={'files': ('规则.md', '规则内容'.encode(), 'text/markdown')})
        assert upload.json()[0]['status'] == 'failed'
        assert 'embedding' in upload.json()[0]['error_message']
        chat = real_client.post('/api/v1/chat', json={'query': '测试问题', 'knowledgeBaseIds': [kb['id']]})
        assert chat.status_code == 422
        logs = real_client.get('/api/v1/request-logs', headers=headers).json()['items']
        assert len(logs) == 1 and logs[0]['status'] == 'failed'
        assert logs[0]['query'] == '测试问题'
        model = real_client.post('/api/v1/model-configs', headers=headers, json={'display_name': '无密钥', 'provider': 'tongyi', 'capability': 'embedding', 'model_name': 'text-embedding-v3'}).json()
        result = real_client.post(f"/api/v1/model-configs/{model['id']}/test", headers=headers).json()
        assert result['status'] == 'error'
        assert '密钥' in result['last_error']
    engine.dispose()


def test_manual_chunk_create_edit_delete_affects_retrieval(client, manager_headers):
    kb = client.post('/api/v1/knowledge-bases', headers=manager_headers, json={'name': '手工分块'}).json()
    doc = client.post(f"/api/v1/knowledge-bases/{kb['id']}/documents", headers=manager_headers, files={'files': ('制度.md', '普通制度内容'.encode(), 'text/markdown')}).json()[0]
    created = client.post(f"/api/v1/documents/{doc['id']}/chunks", headers=manager_headers, json={'content': '火箭报销需要主管确认'})
    assert created.status_code == 201, created.text
    chunk = created.json()
    assert chunk['token_count'] > 0
    search_url = f"/api/v1/knowledge-bases/{kb['id']}/search"
    search = client.post(search_url, json={'query': '火箭报销主管', 'rerank': False}).json()
    assert any(item['chunkId'] == chunk['id'] for item in search['items'])
    edited = client.patch('/api/v1/chunks/' + chunk['id'], headers=manager_headers, json={'content': '火箭报销由财务审核'})
    assert edited.status_code == 200
    assert edited.json()['token_count'] > 0
    search = client.post(search_url, json={'query': '火箭报销财务', 'rerank': False}).json()
    assert any('财务审核' in item['excerpt'] for item in search['items'])
    assert client.delete('/api/v1/chunks/' + chunk['id'], headers=manager_headers).status_code == 204
    search = client.post(search_url, json={'query': '火箭报销财务', 'rerank': False}).json()
    assert all(item['chunkId'] != chunk['id'] for item in search['items'])
