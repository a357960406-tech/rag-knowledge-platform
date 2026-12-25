def test_publish_use_snapshot_and_rollback(client, admin_headers):
    kb = client.post('/api/v1/knowledge-bases', headers=admin_headers, json={'name':'发布知识'}).json()
    doc = client.post(f"/api/v1/knowledge-bases/{kb['id']}/documents", headers=admin_headers, files={'files':('规则.md','报销应经财务审批。'.encode(),'text/markdown')})
    assert doc.json()[0]['status'] == 'ready'
    agent = client.post('/api/v1/agents', headers=admin_headers, json={'name':'发布助手','knowledge_base_ids':[kb['id']], 'system_prompt':'版本一提示', 'use_rerank':False}).json()
    url = f"/api/v1/agents/{agent['id']}/versions"
    first = client.post(url, headers=admin_headers, json={'note':'第一版'})
    assert first.status_code == 200, first.text
    assert first.json()['version_number'] == 1
    published_conv = client.post('/api/v1/conversations', json={'anonymous_session_id':'version-browser', 'agent_id':agent['id'], 'published_version':1, 'title':'线上会话'}).json()
    draft_conv = client.post('/api/v1/conversations', json={'anonymous_session_id':'version-browser', 'agent_id':agent['id'], 'title':'草稿会话'}).json()
    assert client.get('/api/v1/conversations', params={'anonymous_session_id':'version-browser', 'agent_id':agent['id'], 'draft_only':'true'}).json()['items'][0]['id'] == draft_conv['id']
    assert client.get('/api/v1/conversations', params={'anonymous_session_id':'version-browser', 'agent_id':agent['id'], 'published_version':1}).json()['items'][0]['id'] == published_conv['id']
    assert client.post('/api/v1/chat', json={'agentId':agent['id'], 'conversationId':draft_conv['id'], 'usePublished':True, 'query':'报销由谁审批'}).status_code == 409
    client.patch('/api/v1/agents/' + agent['id'], headers=admin_headers, json={'system_prompt':'版本二提示'})
    response = client.post('/api/v1/chat', json={'agentId':agent['id'], 'usePublished':True, 'query':'报销由谁审批'})
    assert response.status_code == 200, response.text
    logs = client.get('/api/v1/request-logs', headers=admin_headers).json()['items']
    assert '版本一提示' in logs[0]['details']['trace']['messages'][0]['content']
    assert logs[0]['details']['published_version'] == 1
    second = client.post(url, headers=admin_headers, json={'note':'第二版'})
    assert second.json()['version_number'] == 2
    assert client.post('/api/v1/chat', json={'agentId':agent['id'], 'conversationId':published_conv['id'], 'usePublished':True, 'query':'报销由谁审批'}).status_code == 409
    assert client.post(url + '/1/activate', headers=admin_headers).status_code == 200
    assert client.get('/api/v1/agents/' + agent['id']).json()['published_version'] == 1
    assert client.get('/api/v1/agents/' + agent['id']).json()['system_prompt'] == '版本二提示'
    assert len(client.get(url).json()) == 2


def test_publish_rejects_unsupported_and_unpublished_run(client, admin_headers):
    app = client.post('/api/v1/agents', headers=admin_headers, json={'name':'未发布'}).json()
    assert client.post('/api/v1/chat', json={'agentId':app['id'], 'usePublished':True, 'query':'测试'}).status_code == 409
    assert client.post('/api/v1/agents/' + app['id'] + '/versions', headers=admin_headers, json={}).status_code == 422
