from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.crypto import SecretCipher
from app.models import ModelConfig


def test_model_config_hides_secret_and_enforces_admin(client, admin_headers) -> None:
    payload = {
        "display_name": "通义对话模型",
        "provider": "tongyi",
        "capability": "llm",
        "model_name": "qwen-plus",
        "api_key": "sk-test-12345678",
        "is_default": True,
    }
    assert client.post("/api/v1/model-configs", json=payload).status_code == 403

    response = client.post(
        "/api/v1/model-configs", headers=admin_headers, json=payload
    )
    assert response.status_code == 201, response.text
    model = response.json()
    assert model["api_key_last_four"] == "5678"
    assert "api_key" not in model
    assert "encrypted_api_key" not in model
    assert "sk-test" not in response.text
    with Session(client.app.state.db_engine) as db:
        stored = db.scalar(select(ModelConfig).where(ModelConfig.id == model["id"]))
        assert stored is not None
        assert stored.encrypted_api_key != payload["api_key"]
        assert (
            SecretCipher("test-secret-key").decrypt(stored.encrypted_api_key)
            == payload["api_key"]
        )

    listed = client.get("/api/v1/model-configs", headers=admin_headers)
    assert listed.status_code == 200
    assert listed.json()["items"][0]["is_default"] is True


def test_conversation_messages_log_and_task_flow(
    client, admin_headers, manager_headers
) -> None:
    knowledge_base = client.post(
        "/api/v1/knowledge-bases",
        headers=manager_headers,
        json={"name": "人事制度"},
    ).json()
    conversation_response = client.post(
        "/api/v1/conversations",
        json={
            "anonymous_session_id": "browser-session-1",
            "title": "福利咨询",
            "selected_knowledge_base_ids": [knowledge_base["id"]],
        },
    )
    assert conversation_response.status_code == 201
    conversation = conversation_response.json()

    message_response = client.post(
        f"/api/v1/conversations/{conversation['id']}/messages",
        json={
            "role": "assistant",
            "content": "试用期员工可享受基础福利。",
            "prompt_tokens": 20,
            "completion_tokens": 15,
            "citations": [{"chunk_id": "chunk-1", "filename": "员工手册.pdf"}],
        },
    )
    assert message_response.status_code == 201, message_response.text
    assert message_response.json()["total_tokens"] == 35
    messages = client.get(
        f"/api/v1/conversations/{conversation['id']}/messages"
    ).json()
    assert messages["total"] == 1

    log_response = client.post(
        "/api/v1/request-logs",
        headers=admin_headers,
        json={
            "trace_id": "trace-001",
            "conversation_id": conversation["id"],
            "anonymous_session_id": "browser-session-1",
            "display_role": "user",
            "query": "试用期福利有哪些？",
            "answer": "试用期员工可享受基础福利。",
            "knowledge_base_ids": [knowledge_base["id"]],
            "provider": "tongyi",
            "model_name": "qwen-plus",
            "prompt_tokens": 20,
            "completion_tokens": 15,
            "retrieval_ms": 80,
            "rerank_ms": 30,
            "generation_ms": 600,
            "total_ms": 760,
            "citation_count": 1,
        },
    )
    assert log_response.status_code == 201, log_response.text
    assert log_response.json()["total_tokens"] == 35
    assert client.get("/api/v1/request-logs").status_code == 403
    assert client.get(
        "/api/v1/request-logs?q=福利", headers=admin_headers
    ).json()["total"] == 1

    task_response = client.post(
        "/api/v1/tasks",
        headers=manager_headers,
        json={
            "task_type": "index_rebuild",
            "knowledge_base_id": knowledge_base["id"],
            "stage": "embedding",
            "progress": 25,
        },
    )
    assert task_response.status_code == 201, task_response.text
    task = task_response.json()
    updated = client.patch(
        f"/api/v1/tasks/{task['id']}",
        headers=manager_headers,
        json={"status": "succeeded", "progress": 100},
    )
    assert updated.status_code == 200
    assert updated.json()["progress"] == 100

