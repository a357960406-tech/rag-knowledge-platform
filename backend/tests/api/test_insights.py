def test_insights_use_recorded_logs_and_report_unknowns(client, admin_headers):
    assert client.get('/api/v1/insights').status_code == 403
    for query, details in [('未命中问题', {'retrieved_count': 0}), ('无检索计数', {})]:
        response = client.post('/api/v1/request-logs', headers=admin_headers, json={
            'trace_id': query, 'query': query, 'total_tokens': 12, 'anonymous_session_id': 'same-session', 'details': details,
        })
        assert response.status_code == 201
    data = client.get('/api/v1/insights?days=7', headers=admin_headers).json()
    assert data['calls'] == 2
    assert data['anonymous_sessions'] == 1
    assert data['tokens'] == 24
    assert sum(day['count'] for day in data['daily']) == 2
    assert data['gaps'] == [{'query': '未命中问题', 'count': 1}]
    assert data['ranking'][0]['name'] == '未关联应用'
    assert client.get('/api/v1/insights?days=31', headers=admin_headers).status_code == 422
