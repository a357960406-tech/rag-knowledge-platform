def test_storage_reports_disk_capacity_for_manager(client, manager_headers):
    result = client.get('/api/v1/storage-info', headers=manager_headers)
    assert result.status_code == 200
    data = result.json()
    assert data['total_bytes'] > 0
    assert data['used_bytes'] + data['free_bytes'] <= data['total_bytes']
    assert client.get('/api/v1/storage-info').status_code == 403
