def _knowledge_base(client, manager_headers) -> dict:
    response = client.post(
        "/api/v1/knowledge-bases",
        headers=manager_headers,
        json={"name": "部署知识库", "description": "产品部署与扩展说明"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_upload_search_chat_and_observability_flow(
    client, manager_headers, admin_headers
) -> None:
    knowledge_base = _knowledge_base(client, manager_headers)
    content = (
        "# 单机部署与扩展\n\n"
        "第一版可部署在单台服务器。业务增长后，可将 PostgreSQL、Redis、"
        "Qdrant 和任务 Worker 分别迁移为独立服务，并增加 API 实例。"
    ).encode("utf-8")
    uploaded = client.post(
        f"/api/v1/knowledge-bases/{knowledge_base['id']}/documents",
        headers=manager_headers,
        files={"files": ("部署指南.md", content, "text/markdown")},
    )
    assert uploaded.status_code == 201, uploaded.text
    document = uploaded.json()[0]
    assert document["status"] == "ready"
    assert document["chunk_count"] >= 1

    search = client.post(
        f"/api/v1/knowledge-bases/{knowledge_base['id']}/search",
        json={
            "query": "单机部署后如何扩展服务？",
            "recallCount": 8,
            "resultCount": 3,
            "rerank": True,
        },
    )
    assert search.status_code == 200, search.text
    search_result = search.json()
    assert search_result["items"][0]["file"] == "部署指南.md"
    assert "page" not in search_result["items"][0]
    original = client.get(f"/api/v1/documents/{document['id']}/content")
    assert original.status_code == 200
    assert original.content == content

    chat = client.post(
        "/api/v1/chat",
        json={
            "conversationId": "demo",
            "query": "单机部署后如何扩展服务？",
            "knowledgeBaseIds": [knowledge_base["id"]],
        },
    )
    assert chat.status_code == 200, chat.text
    answer = chat.json()
    assert answer["conversationId"] == "demo"
    assert answer["message"]["citations"][0]["file"] == "部署指南.md"
    assert "S1" in answer["message"]["content"]
    assert "PostgreSQL" in answer["message"]["content"]
    assert "不得编造来源" not in answer["message"]["content"]

    history = client.get("/api/v1/conversations/demo/messages")
    assert history.status_code == 200
    assert history.json()["total"] == 2

    logs = client.get("/api/v1/request-logs", headers=admin_headers)
    assert logs.status_code == 200
    assert logs.json()["total"] == 1
    assert logs.json()["items"][0]["query"] == "单机部署后如何扩展服务？"
    trace = logs.json()["items"][0]["details"]["trace"]
    assert trace["retrieved"][0]["filename"] == "部署指南.md"
    assert trace["messages"][-1]["role"] == "user"
    assert trace["model_output"] == answer["message"]["content"]


def test_model_connectivity_check_uses_local_fallback_without_key(
    client, admin_headers
) -> None:
    created = client.post(
        "/api/v1/model-configs",
        headers=admin_headers,
        json={
            "display_name": "开发环境 Embedding",
            "provider": "tongyi",
            "capability": "embedding",
            "model_name": "text-embedding-v3",
            "is_default": True,
        },
    )
    assert created.status_code == 201, created.text
    tested = client.post(
        f"/api/v1/model-configs/{created.json()['id']}/test",
        headers=admin_headers,
    )
    assert tested.status_code == 200, tested.text
    assert tested.json()["status"] == "available"
    assert tested.json()["dimensions"] == 64


def test_import_builds_editable_searchable_document_metadata(
    client, manager_headers
) -> None:
    knowledge_base = _knowledge_base(client, manager_headers)
    content = (
        "# 差旅管理制度\n\n"
        "版本：V2.1\n"
        "生效日期：2026年10月1日\n"
        "责任部门：财务部\n"
        "适用对象：全体员工\n\n"
        + "员工出差前应提交审批，住宿费用按照城市等级据实报销。" * 16
    ).encode("utf-8")
    uploaded = client.post(
        f"/api/v1/knowledge-bases/{knowledge_base['id']}/documents",
        headers=manager_headers,
        files={"files": ("差旅制度.md", content, "text/markdown")},
    )
    assert uploaded.status_code == 201, uploaded.text
    document = uploaded.json()[0]
    metadata = document["source_metadata"]["business_metadata"]
    assert metadata["version"] == "V2.1"
    assert "2026年10月1日" in metadata["time"]
    assert "财务部" in metadata["owners"]
    assert "全体员工" in metadata["subjects"]
    assert metadata["keywords"]
    assert metadata["possible_questions"]

    chunks = client.get(f"/api/v1/documents/{document['id']}/chunks").json()
    metadata_chunks = [
        item for item in chunks["items"] if item["content_type"] == "metadata"
    ]
    assert len(metadata_chunks) == 1
    assert "负责人或责任部门：财务部" in metadata_chunks[0]["content"]

    configured = client.patch(
        f"/api/v1/knowledge-bases/{knowledge_base['id']}",
        headers=manager_headers,
        json={
            "parse_config": {"max_chars": 100, "overlap_chars": 0},
            "retrieval_config": {
                "recall_count": 4,
                "result_count": 1,
                "use_rerank": False,
            },
        },
    )
    assert configured.status_code == 200, configured.text
    rebuilt = client.post(
        f"/api/v1/knowledge-bases/{knowledge_base['id']}/documents/rebuild",
        headers=manager_headers,
    )
    assert rebuilt.status_code == 200, rebuilt.text
    assert rebuilt.json()[0]["id"] == document["id"]
    assert rebuilt.json()[0]["chunk_count"] == document["chunk_count"]
    detail = client.get(f"/api/v1/knowledge-bases/{knowledge_base['id']}").json()
    assert detail["active_index_version"] == 1

    updated = client.patch(
        f"/api/v1/documents/{document['id']}/metadata",
        headers=manager_headers,
        json={
            "time": ["2026年10月1日"],
            "version": "V2.2",
            "subjects": ["全体员工"],
            "owners": ["财务运营部"],
            "keywords": ["差旅", "报销", "住宿标准"],
            "possible_questions": ["差旅制度由谁负责？"],
            "summary": "规定员工差旅审批与费用报销标准。",
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["source_metadata"]["business_metadata"]["version"] == "V2.2"

    search = client.post(
        f"/api/v1/knowledge-bases/{knowledge_base['id']}/search",
        json={"query": "差旅制度由谁负责？"},
    )
    assert search.status_code == 200, search.text
    assert len(search.json()["items"]) == 1
    assert any("财务运营部" in item["excerpt"] for item in search.json()["items"])
