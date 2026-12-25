def test_root_and_versioned_health(client) -> None:
    root_response = client.get("/health")
    api_response = client.get("/api/v1/health")

    assert root_response.status_code == 200
    assert api_response.json() == {
        "status": "ok",
        "database": "ok",
        "version": "0.1.0",
    }
    assert api_response.headers["X-Trace-ID"]
    assert float(api_response.headers["X-Process-Time-Ms"]) >= 0


def test_role_header_is_validated(client) -> None:
    response = client.post(
        "/api/v1/knowledge-bases",
        headers={"X-Role": "owner"},
        json={"name": "无效角色测试"},
    )
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "INVALID_ROLE"

