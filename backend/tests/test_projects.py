def test_create_project(client):
    response = client.post(
        "/api/v1/projects",
        json={
            "name": "Test Project",
            "repository": "https://github.com/example/repo",
        },
    )

    assert response.status_code == 201

    data = response.json()
    assert data["id"] > 0
    assert data["name"] == "Test Project"
    assert data["repository"] == "https://github.com/example/repo"
    assert "created_at" in data


def test_list_projects(client):
    client.post(
        "/api/v1/projects",
        json={"name": "Project A"},
    )
    client.post(
        "/api/v1/projects",
        json={"name": "Project B"},
    )

    response = client.get("/api/v1/projects")

    assert response.status_code == 200
    assert len(response.json()) == 2
    assert response.json()[0]["name"] == "Project B"


def test_get_missing_project_returns_404(client):
    response = client.get("/api/v1/projects/9999")

    assert response.status_code == 404
    assert response.json()["detail"] == "Project not found."


def test_blank_project_name_is_rejected(client):
    response = client.post(
        "/api/v1/projects",
        json={"name": "   "},
    )

    assert response.status_code == 422
