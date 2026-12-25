def test_evaluation_replays_and_persists_snapshot(client, admin_headers):
    kb = client.post('/api/v1/knowledge-bases', headers=admin_headers, json={'name': '评测知识库'}).json()
    uploaded = client.post(f"/api/v1/knowledge-bases/{kb['id']}/documents", headers=admin_headers, files={'files': ('规定.md', '申请报销需要经理审批。'.encode(), 'text/markdown')})
    assert uploaded.json()[0]['status'] == 'ready'
    agent = client.post('/api/v1/agents', headers=admin_headers, json={'name': '评测助手', 'knowledge_base_ids': [kb['id']], 'use_rerank': False}).json()
    case_ids = []
    for index, expected in enumerate(['经理审批', '不存在的内容', '']):
        log = client.post('/api/v1/request-logs', headers=admin_headers, json={'trace_id': f'source-{index}', 'query': '申请报销需要谁审批？', 'answer': '原始回答'}).json()
        saved = client.put('/api/v1/evaluation-cases', headers=admin_headers, json={'log_id': log['id'], 'kind': 'Bad Case', 'expected': expected}).json()
        case_ids.append(saved['id'])
    response = client.post('/api/v1/evaluation-runs', headers=admin_headers, json={'agent_id': agent['id'], 'case_ids': case_ids})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result['status'] == 'completed'
    assert [item['status'] for item in result['results']] == ['passed', 'failed', 'unjudged']
    assert result['results'][0]['original_answer'] == '原始回答'
    assert result['results'][0]['citations'][0]['file'] == '规定.md'
    assert len({item['trace_id'] for item in result['results']}) == 3
    client.delete('/api/v1/evaluation-cases/' + case_ids[0], headers=admin_headers)
    assert client.get('/api/v1/evaluation-runs', headers=admin_headers).json()[0]['results'][0]['expected'] == '经理审批'


def test_evaluation_requires_supported_agent_and_unique_cases(client, admin_headers):
    agent = client.post('/api/v1/agents', headers=admin_headers, json={'name': '报告助手', 'application_type': 'report_writer'}).json()
    response = client.post('/api/v1/evaluation-runs', headers=admin_headers, json={'agent_id': agent['id'], 'case_ids': ['1']})
    assert response.status_code == 422
    assert client.get('/api/v1/evaluation-runs').status_code == 403


def test_evaluate_saved_workflow_without_models(client, admin_headers):
    agent = client.post('/api/v1/agents', headers=admin_headers, json={'name':'文本评测流程','application_type':'report_writer'}).json()
    url = f"/api/v1/agents/{agent['id']}/workflow"
    graph = {'nodes':[{'id':'s','type':'流程开始','name':'流程开始'},{'id':'e','type':'指定回复','name':'回复','values':{'text':'结果：{{流程开始.用户问题}}'}}], 'edges':[{'from':'s','to':'e'}]}
    assert client.put(url, headers=admin_headers, json=graph).status_code == 200
    log = client.post('/api/v1/request-logs', headers=admin_headers, json={'trace_id':'source', 'query':'测试问题'}).json()
    case = client.put('/api/v1/evaluation-cases', headers=admin_headers, json={'log_id':log['id'],'kind':'Good Case','expected':'结果：测试问题'}).json()
    run = client.post('/api/v1/evaluation-runs', headers=admin_headers, json={'agent_id':agent['id'], 'case_ids':[case['id']]})
    assert run.status_code == 200, run.text
    result = run.json()['results'][0]
    assert result['status'] == 'passed'
    logs = client.get('/api/v1/request-logs', headers=admin_headers).json()['items']
    assert any(item['trace_id'] == result['trace_id'] and item['details']['execution_source'] == 'workflow_debug' for item in logs)
