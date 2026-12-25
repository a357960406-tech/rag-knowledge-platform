def test_conversation_agent_crud_and_chat_binding(
    client, manager_headers
) -> None:
    knowledge_base = client.post(
        "/api/v1/knowledge-bases",
        headers=manager_headers,
        json={"name": "客服知识", "description": "服务流程"},
    ).json()
    uploaded = client.post(
        f"/api/v1/knowledge-bases/{knowledge_base['id']}/documents",
        headers=manager_headers,
        files={
            "files": (
                "服务流程.md",
                "# 投诉升级\n重大投诉应在二十分钟内升级到服务主管。".encode(),
                "text/markdown",
            )
        },
    )
    assert uploaded.status_code == 201, uploaded.text

    forbidden = client.post("/api/v1/agents", json={"name": "无权创建"})
    assert forbidden.status_code == 403
    created = client.post(
        "/api/v1/agents",
        headers=manager_headers,
        json={
            "name": "客服问答助手",
            "description": "测试客服知识召回",
            "system_prompt": "回答要简洁。",
            "knowledge_base_ids": [knowledge_base["id"]],
            "recall_count": 8,
            "result_count": 3,
            "use_rerank": True,
        },
    )
    assert created.status_code == 201, created.text
    agent = created.json()
    assert client.get("/api/v1/agents").json()["total"] == 1
    empty_history = client.get(
        f"/api/v1/conversations/agent-{agent['id']}/messages"
    )
    assert empty_history.status_code == 200
    assert empty_history.json()["items"] == []

    answer = client.post(
        "/api/v1/chat",
        json={
            "agentId": agent["id"],
            "conversationId": "agent-debug-session",
            "query": "重大投诉多久升级？",
            "knowledgeBaseIds": [],
        },
    )
    assert answer.status_code == 200, answer.text
    assert "二十分钟" in answer.json()["message"]["content"]
    assert answer.json()["message"]["citations"][0]["file"] == "服务流程.md"

    updated = client.patch(
        f"/api/v1/agents/{agent['id']}",
        headers=manager_headers,
        json={"result_count": 2, "enabled": False},
    )
    assert updated.status_code == 200
    assert updated.json()["enabled"] is False
    disabled = client.post(
        "/api/v1/chat",
        json={"agentId": agent["id"], "query": "测试", "knowledgeBaseIds": []},
    )
    assert disabled.status_code == 409


def test_agents_use_shared_file_chunks(client, manager_headers) -> None:
    kb = client.post('/api/v1/knowledge-bases', headers=manager_headers, json={'name': '共享文档'}).json()
    result = client.post(f"/api/v1/knowledge-bases/{kb['id']}/documents", headers=manager_headers, files={'files': ('制度.md', '重大投诉应立即联系售后主管。'.encode(), 'text/markdown')})
    assert result.status_code == 201
    for name in ['客服一', '客服二']:
        agent = client.post('/api/v1/agents', headers=manager_headers, json={'name': name, 'knowledge_base_ids': [kb['id']]}).json()
        response = client.post('/api/v1/chat', json={'agentId': agent['id'], 'query': '重大投诉联系谁', 'knowledgeBaseIds': []})
        assert response.status_code == 200
        assert response.json()['message']['citations'][0]['file'] == '制度.md'


def test_agent_scenario_settings_are_persisted(client, manager_headers):
    payload = {'name': '报告助手', 'application_type': 'report_writer', 'application_settings': {'outputFormat': 'docx', 'citationRequired': True}}
    created = client.post('/api/v1/agents', headers=manager_headers, json=payload)
    assert created.status_code == 201, created.text
    agent_id = created.json()['id']
    loaded = client.get('/api/v1/agents/' + agent_id).json()
    assert loaded['application_type'] == 'report_writer'
    assert loaded['application_settings'] == payload['application_settings']
    updated = client.patch('/api/v1/agents/' + agent_id, headers=manager_headers, json={'application_type': 'copywriter', 'application_settings': {'variants': 3}})
    assert updated.status_code == 200
    assert client.get('/api/v1/agents/' + agent_id).json()['application_settings'] == {'variants': 3}
    assert client.post('/api/v1/agents', headers=manager_headers, json={'name': 'invalid', 'application_type': 'other'}).status_code == 422
