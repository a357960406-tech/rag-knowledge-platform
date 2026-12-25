def test_conversation_ids_separate_histories_and_agents(client, admin_headers):
    kb = client.post('/api/v1/knowledge-bases', headers=admin_headers, json={'name': '会话库'}).json()
    client.post(f"/api/v1/knowledge-bases/{kb['id']}/documents", headers=admin_headers, files={'files': ('规则.md', '审批由负责人完成。'.encode(), 'text/markdown')})
    a = client.post('/api/v1/agents', headers=admin_headers, json={'name': '助手一', 'knowledge_base_ids': [kb['id']], 'use_rerank': False}).json()
    b = client.post('/api/v1/agents', headers=admin_headers, json={'name': '助手二', 'knowledge_base_ids': [kb['id']], 'use_rerank': False}).json()
    ids = []
    for browser in ['browser-a', 'browser-b']:
        response = client.post('/api/v1/conversations', json={'anonymous_session_id': browser, 'agent_id': a['id'], 'title': browser})
        assert response.status_code == 201
        ids.append(response.json()['id'])
        assert client.post('/api/v1/chat', json={'agentId':a['id'], 'conversationId':ids[-1], 'query':'审批由谁完成'}).status_code == 200
    assert ids[0] != ids[1]
    assert client.get('/api/v1/conversations', params={'anonymous_session_id':'browser-a', 'agent_id':a['id']}).json()['items'][0]['id'] == ids[0]
    assert len(client.get('/api/v1/conversations/' + ids[0] + '/messages').json()['items']) == 2
    assert client.post('/api/v1/chat', json={'agentId':b['id'], 'conversationId':ids[0], 'query':'审批由谁完成'}).status_code == 409
    assert client.get('/api/v1/conversations', params={'anonymous_session_id':'browser-a', 'agent_id':b['id']}).json()['items'] == []
