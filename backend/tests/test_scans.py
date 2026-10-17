def create_project(client):
    response = client.post(
        "/api/v1/projects",
        json={"name": "Scan Test Project"},
    )
    assert response.status_code == 201
    return response.json()["id"]


def create_scan(client, project_id):
    response = client.post(
        f"/api/v1/projects/{project_id}/scans"
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_create_and_get_scan(client):
    project_id = create_project(client)
    scan_id = create_scan(client, project_id)

    response = client.get(f"/api/v1/scans/{scan_id}")

    assert response.status_code == 200
    assert response.json()["id"] == scan_id
    assert response.json()["project_id"] == project_id
    assert response.json()["status"] == "pending"
    assert response.json()["started_at"] is None
    assert response.json()["ended_at"] is None


def test_list_project_scans(client):
    project_id = create_project(client)
    create_scan(client, project_id)
    create_scan(client, project_id)

    response = client.get(
        f"/api/v1/projects/{project_id}/scans"
    )

    assert response.status_code == 200
    assert len(response.json()) == 2


def test_missing_scan_returns_404(client):
    response = client.get("/api/v1/scans/9999")

    assert response.status_code == 404
    assert response.json()["detail"] == "Scan not found."


def test_scan_status_transitions(client):
    project_id = create_project(client)
    scan_id = create_scan(client, project_id)

    # pending -> running
    response = client.patch(
        f"/api/v1/scans/{scan_id}/status",
        json={"status": "running"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "running"
    assert response.json()["started_at"] is not None

    # running -> completed
    response = client.patch(
        f"/api/v1/scans/{scan_id}/status",
        json={"status": "completed"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "completed"
    assert response.json()["ended_at"] is not None


def test_invalid_scan_status_transition_returns_409(client):
    project_id = create_project(client)
    scan_id = create_scan(client, project_id)

    # A pending scan cannot jump directly to completed.
    response = client.patch(
        f"/api/v1/scans/{scan_id}/status",
        json={"status": "completed"},
    )

    assert response.status_code == 409
    assert "Invalid scan status transition" in response.json()["detail"]


def test_invalid_status_value_returns_422(client):
    project_id = create_project(client)
    scan_id = create_scan(client, project_id)

    response = client.patch(
        f"/api/v1/scans/{scan_id}/status",
        json={"status": "unknown"},
    )

    assert response.status_code == 422
