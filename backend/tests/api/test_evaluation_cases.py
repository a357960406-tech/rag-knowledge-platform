def test_collect_update_and_remove_case(client, admin_headers):
    log = client.post('/api/v1/request-logs', headers=admin_headers, json={
        'trace_id': 'trace-test', 'query': '测试问题', 'answer': '测试回答'
    }).json()
    url = '/api/v1/evaluation-cases'
    payload = {'log_id': log['id'], 'kind': 'Bad Case', 'note': '引用错误', 'expected': '正确答案'}
    saved = client.put(url, headers=admin_headers, json=payload)
    assert saved.status_code == 200
    assert saved.json()['answer'] == '测试回答'
    case_id = saved.json()['id']
    payload['kind'] = 'Good Case'
    assert client.put(url, headers=admin_headers, json=payload).json()['id'] == case_id
    assert len(client.get(url, headers=admin_headers).json()) == 1
    assert client.delete('/api/v1/request-logs/' + log['id'], headers=admin_headers).status_code == 204
    assert client.get(url, headers=admin_headers).json()[0]['query'] == '测试问题'
    assert client.put(url, headers=admin_headers, json=payload).status_code == 200
    assert client.delete(url + '/' + case_id, headers=admin_headers).status_code == 204
    assert client.get(url, headers=admin_headers).json() == []


def test_case_requires_real_log_and_admin(client, admin_headers):
    payload = {'log_id': 'missing', 'kind': 'Good Case'}
    assert client.put('/api/v1/evaluation-cases', headers=admin_headers, json=payload).status_code == 404
    assert client.get('/api/v1/evaluation-cases').status_code == 403
    assert client.put('/api/v1/evaluation-cases', headers=admin_headers, json={**payload, 'kind': 'unknown'}).status_code == 422
