def test_create_project_returns_owner_detail(harness) -> None:
    harness.seed_user("alice")
    harness.as_user("alice")

    response = harness.client.post(
        "/services/dm-platform-api/api/projects", json={"name": "Sales"}
    )

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Sales"
    assert body["access"] == "owner"
    assert body["id"]
    assert body["owner_id"]
    assert body["members"] == []


def test_create_project_requires_authenticated_identity(harness) -> None:
    from fastapi import HTTPException

    from dm_platform.services.identity import get_current_identity

    def missing_identity():
        raise HTTPException(status_code=401, detail="missing")

    from dm_platform.main import app

    app.dependency_overrides[get_current_identity] = missing_identity

    response = harness.client.post(
        "/services/dm-platform-api/api/projects", json={"name": "Sales"}
    )
    assert response.status_code == 401


def test_list_projects_returns_owned_and_shared(harness) -> None:
    alice_id = harness.seed_user("alice")
    harness.seed_user("bob")

    harness.as_user("alice")
    created = harness.client.post(
        "/services/dm-platform-api/api/projects", json={"name": "A"}
    )
    assert created.status_code == 201
    project_id = created.json()["id"]

    bob_id = harness.seed_user("bob")
    granted = harness.client.put(
        f"/services/dm-platform-api/api/projects/{project_id}/members/{bob_id}",
        json={"access": "view"},
    )
    assert granted.status_code == 200

    harness.as_user("bob")
    listed = harness.client.get("/services/dm-platform-api/api/projects")
    assert listed.status_code == 200
    names = {item["name"]: item["access"] for item in listed.json()}
    assert names == {"A": "view"}

    harness.as_user("alice")
    listed = harness.client.get("/services/dm-platform-api/api/projects")
    assert listed.status_code == 200
    names = {item["name"]: item["access"] for item in listed.json()}
    assert names == {"A": "owner"}
    assert alice_id


def test_get_project_detail_lists_members(harness) -> None:
    harness.seed_user("alice")
    bob_id = harness.seed_user("bob")

    harness.as_user("alice")
    created = harness.client.post(
        "/services/dm-platform-api/api/projects", json={"name": "A"}
    )
    project_id = created.json()["id"]
    harness.client.put(
        f"/services/dm-platform-api/api/projects/{project_id}/members/{bob_id}",
        json={"access": "edit"},
    )

    detail = harness.client.get(
        f"/services/dm-platform-api/api/projects/{project_id}"
    )
    assert detail.status_code == 200
    body = detail.json()
    assert body["access"] == "owner"
    assert [member["username"] for member in body["members"]] == ["bob"]
