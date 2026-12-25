def test_knowledge_to_chat_to_case_evaluation_and_observation(client, admin_headers):
    kb = client.post('/api/v1/knowledge-bases', headers=admin_headers, json={'name': '流程验证知识库'}).json()
    uploaded = client.post(f"/api/v1/knowledge-bases/{kb['id']}/documents", headers=admin_headers, files={'files': ('服务规则.md', '服务申请应由部门主管审批。'.encode(), 'text/markdown')})
    assert uploaded.status_code == 201 and uploaded.json()[0]['status'] == 'ready'
    agent = client.post('/api/v1/agents', headers=admin_headers, json={'name': '流程验证助手', 'knowledge_base_ids': [kb['id']], 'use_rerank': False}).json()
    search = client.post(f"/api/v1/knowledge-bases/{kb['id']}/search", json={'query': '服务申请谁审批', 'rerank': False})
    assert search.status_code == 200 and search.json()['items']
    chat = client.post('/api/v1/chat', json={'agentId': agent['id'], 'query': '服务申请谁审批'})
    assert chat.status_code == 200, chat.text
    assert chat.json()['message']['citations'][0]['file'] == '服务规则.md'
    logs = client.get('/api/v1/request-logs', headers=admin_headers).json()['items']
    assert len(logs) == 1 and logs[0]['details']['trace']['messages']
    case = client.put('/api/v1/evaluation-cases', headers=admin_headers, json={'log_id': logs[0]['id'], 'kind': 'Good Case', 'expected': '部门主管审批'}).json()
    run = client.post('/api/v1/evaluation-runs', headers=admin_headers, json={'agent_id': agent['id'], 'case_ids': [case['id']]})
    assert run.status_code == 200 and run.json()['results'][0]['status'] == 'passed'
    assert client.get('/api/v1/evaluation-runs', headers=admin_headers).json()[0]['id'] == run.json()['id']
    assert client.get('/api/v1/insights', headers=admin_headers).json()['calls'] == 1
    assert len(client.get('/api/v1/request-logs', headers=admin_headers).json()['items']) == 2


def test_workflow_publish_run_case_feedback_and_evaluation(client, admin_headers):
    app = client.post('/api/v1/agents', headers=admin_headers, json={'name':'发布流程闭环','application_type':'report_writer'}).json()
    base = f"/api/v1/agents/{app['id']}"
    graph = {'nodes':[{'id':'s','type':'流程开始','name':'流程开始'}, {'id':'e','type':'指定回复','name':'回复','values':{'text':'结果：{{流程开始.用户问题}}'}}], 'edges':[{'from':'s','to':'e'}]}
    assert client.put(base+'/workflow', headers=admin_headers, json=graph).status_code == 200
    assert client.post(base+'/versions', headers=admin_headers, json={}).status_code == 200
    output = client.post(base+'/workflow/run', json={'query':'项目进度','use_published':True,'anonymous_session_id':'browser-test','expected_version':1})
    assert output.status_code == 200 and output.json()['output'] == '结果：项目进度'
    logs = client.get('/api/v1/request-logs', headers=admin_headers).json()['items']
    assert logs[0]['trace_id'] == output.json()['id']
    case = client.put('/api/v1/evaluation-cases', headers=admin_headers, json={'log_id':logs[0]['id'],'kind':'Good Case','expected':'结果：项目进度'}).json()
    replay = client.post('/api/v1/evaluation-runs', headers=admin_headers, json={'agent_id':app['id'],'case_ids':[case['id']]})
    assert replay.status_code == 200 and replay.json()['results'][0]['status'] == 'passed'
    assert client.get('/api/v1/insights', headers=admin_headers).json()['calls'] == 1
