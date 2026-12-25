def test_workflow_saved_runs_and_records_results(client, manager_headers):
    app = client.post('/api/v1/agents', headers=manager_headers, json={'name':'文字流程', 'application_type':'report_writer'}).json()
    url = f"/api/v1/agents/{app['id']}/workflow"
    graph = {'nodes':[{'id':'start','type':'流程开始','name':'流程开始'}, {'id':'text','type':'文本拼接','name':'整理文本','values':{'template':'主题：{{流程开始.用户问题}}'}}, {'id':'end','type':'指定回复','name':'输出','values':{'text':'最终结果：{{整理文本.结果}}'}}], 'edges':[{'from':'start','to':'text'},{'from':'text','to':'end'}]}
    assert client.put(url, headers=manager_headers, json=graph).status_code == 200
    assert client.get(url, headers=manager_headers).json()['graph']['nodes'][1]['name'] == '整理文本'
    response = client.post(url + '/run', headers=manager_headers, json={'query':'测试主题'})
    assert response.status_code == 200
    assert response.json()['output'] == '最终结果：主题：测试主题'
    assert [event['status'] for event in response.json()['events']] == ['success'] * 3
    assert client.get(url + '/runs', headers=manager_headers).json()[0]['id'] == response.json()['id']
    graph['nodes'][1]['values']['template'] = '{{不存在.结果}}'
    assert client.put(url, headers=manager_headers, json=graph).status_code == 200
    failed = client.post(url + '/run', headers=manager_headers, json={'query':'测试主题'}).json()
    assert failed['status'] == 'failed' and '变量不存在' in failed['events'][-1]['error']


def test_workflow_rejects_cycles_and_unsupported_nodes(client, manager_headers):
    app = client.post('/api/v1/agents', headers=manager_headers, json={'name':'流程校验'}).json()
    url = f"/api/v1/agents/{app['id']}/workflow"
    graph = {'nodes':[{'id':'s','type':'流程开始','name':'开始'}, {'id':'e','type':'指定回复','name':'回复'}], 'edges':[{'from':'s','to':'e'},{'from':'e','to':'s'}]}
    assert client.put(url, headers=manager_headers, json=graph).status_code == 422
    graph['nodes'][1]['type']='代码运行'
    assert client.put(url, headers=manager_headers, json=graph).status_code == 422
    assert client.get(url).status_code == 403


def test_workflow_knowledge_and_llm_nodes_use_real_pipeline_adapters(client, manager_headers):
    kb = client.post('/api/v1/knowledge-bases', headers=manager_headers, json={'name':'流程资料'}).json()
    client.post(f"/api/v1/knowledge-bases/{kb['id']}/documents", headers=manager_headers, files={'files':('规定.md','员工请假由主管批准。'.encode(),'text/markdown')})
    app = client.post('/api/v1/agents', headers=manager_headers, json={'name':'有知识的流程', 'application_type':'report_writer','knowledge_base_ids':[kb['id']]}).json()
    url = f"/api/v1/agents/{app['id']}/workflow"
    graph = {'nodes':[{'id':'s','type':'流程开始','name':'流程开始'}, {'id':'k','type':'知识库搜索','name':'检索','values':{'kbId':kb['id'],'query':'{{流程开始.用户问题}}'}}, {'id':'a','type':'AI 对话','name':'回答','values':{'prompt':'问题：{{流程开始.用户问题}}\n{{检索.结果}}'}}, {'id':'e','type':'指定回复','name':'输出','values':{'text':'{{回答.结果}}'}}], 'edges':[{'from':'s','to':'k'},{'from':'k','to':'a'},{'from':'a','to':'e'}]}
    assert client.put(url, headers=manager_headers, json=graph).status_code == 200
    run = client.post(url+'/run', headers=manager_headers, json={'query':'员工请假谁批准'}).json()
    assert run['status'] == 'succeeded'
    assert '主管批准' in run['output']
    assert run['events'][1]['citations'][0]['file'] == '规定.md'
    assert run['events'][2]['total_tokens'] > 0


def test_workflow_exports_word_without_models(client, manager_headers):
    from docx import Document
    from io import BytesIO
    agent = client.post('/api/v1/agents', headers=manager_headers, json={'name':'导出流程','application_type':'report_writer'}).json()
    url = f"/api/v1/agents/{agent['id']}/workflow"
    graph = {'nodes':[{'id':'s','type':'流程开始','name':'流程开始'}, {'id':'doc','type':'导出文件','name':'导出','values':{'title':'业务报告','content':'# 结论\n{{流程开始.用户问题}}'}}, {'id':'e','type':'指定回复','name':'回复','values':{'text':'已生成 {{导出.结果}}'}}], 'edges':[{'from':'s','to':'doc'},{'from':'doc','to':'e'}]}
    assert client.put(url, headers=manager_headers, json=graph).status_code == 200
    run = client.post(url+'/run', headers=manager_headers, json={'query':'工作已完成'}).json()
    assert run['output'] == '已生成 业务报告.docx'
    file = client.get(f"{url}/runs/{run['id']}/files/doc", headers=manager_headers)
    assert file.status_code == 200
    assert [p.text for p in Document(BytesIO(file.content)).paragraphs] == ['业务报告','结论','工作已完成']
    assert client.get(f"{url}/runs/{run['id']}/files/doc").status_code == 403


def test_published_workflow_runs_without_model_and_preserves_snapshot(client, manager_headers):
    app = client.post('/api/v1/agents', headers=manager_headers, json={'name':'发布文字流程','application_type':'report_writer'}).json()
    base = f"/api/v1/agents/{app['id']}"
    url = base + '/workflow'
    graph = {'nodes':[{'id':'s','type':'流程开始','name':'流程开始'},{'id':'e','type':'指定回复','name':'回复','values':{'text':'版本一 {{流程开始.用户问题}}'}}], 'edges':[{'from':'s','to':'e'}]}
    assert client.put(url, headers=manager_headers, json=graph).status_code == 200
    published = client.post(base+'/versions', headers=manager_headers, json={'note':'基础流程'})
    assert published.status_code == 200, published.text
    graph['nodes'][1]['values']['text'] = '草稿 {{流程开始.用户问题}}'
    assert client.put(url, headers=manager_headers, json=graph).status_code == 200
    result = client.post(url+'/run', json={'query':'测试','use_published':True,'anonymous_session_id':'browser-a','expected_version':1})
    assert result.status_code == 200, result.text
    assert result.json()['output'] == '版本一 测试'
    assert result.json()['published_version'] == 1
    logs = client.get('/api/v1/request-logs', headers={'X-Role':'admin'}).json()['items']
    assert logs[0]['details']['execution_source'] == 'workflow'
    assert logs[0]['details']['workflow_events'][-1]['output'] == '版本一 测试'
    assert client.get('/api/v1/insights', headers={'X-Role':'admin'}).json()['calls'] == 1
    assert len(client.get(url+'/sessions', params={'anonymous_session_id':'browser-a','expected_version':1}).json()) == 1
    assert client.get(url+'/sessions', params={'anonymous_session_id':'browser-b','expected_version':1}).json() == []
    assert client.post(url+'/run', json={'query':'测试','use_published':True,'anonymous_session_id':'browser-a','expected_version':2}).status_code == 409
    assert client.post(url+'/run', json={'query':'测试'}).status_code == 403
