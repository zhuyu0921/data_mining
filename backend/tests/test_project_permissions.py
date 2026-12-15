def test_owner_can_grant_membership(harness) -> None:
    harness.seed_user("alice")
    bob_id = harness.seed_user("bob")

    harness.as_user("alice")
    created = harness.client.post(
        "/services/dm-platform-api/api/projects", json={"name": "A"}
    )
    project_id = created.json()["id"]

    response = harness.client.put(
        f"/services/dm-platform-api/api/projects/{project_id}/members/{bob_id}",
        json={"access": "edit"},
    )
    assert response.status_code == 200
    assert response.json()["access"] == "edit"


def test_viewer_can_read_but_not_write(harness) -> None:
    harness.seed_user("alice")
    bob_id = harness.seed_user("bob")

    harness.as_user("alice")
    created = harness.client.post(
        "/services/dm-platform-api/api/projects", json={"name": "A"}
    )
    project_id = created.json()["id"]
    harness.client.put(
        f"/services/dm-platform-api/api/projects/{project_id}/members/{bob_id}",
        json={"access": "view"},
    )

    harness.as_user("bob")
    assert (
        harness.client.get(
            f"/services/dm-platform-api/api/projects/{project_id}"
        ).status_code
        == 200
    )
    assert (
        harness.client.patch(
            f"/services/dm-platform-api/api/projects/{project_id}",
            json={"name": "B"},
        ).status_code
        == 403
    )


def test_editor_can_rename_but_not_grant_membership(harness) -> None:
    harness.seed_user("alice")
    bob_id = harness.seed_user("bob")
    carol_id = harness.seed_user("carol")

    harness.as_user("alice")
    created = harness.client.post(
        "/services/dm-platform-api/api/projects", json={"name": "A"}
    )
    project_id = created.json()["id"]
    harness.client.put(
        f"/services/dm-platform-api/api/projects/{project_id}/members/{bob_id}",
        json={"access": "edit"},
    )

    harness.as_user("bob")
    renamed = harness.client.patch(
        f"/services/dm-platform-api/api/projects/{project_id}",
        json={"name": "Renamed"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Renamed"

    denied = harness.client.put(
        f"/services/dm-platform-api/api/projects/{project_id}/members/{carol_id}",
        json={"access": "view"},
    )
    assert denied.status_code == 403


def test_non_member_cannot_read_and_existence_is_not_leaked(harness) -> None:
    harness.seed_user("alice")
    harness.seed_user("carol")

    harness.as_user("alice")
    created = harness.client.post(
        "/services/dm-platform-api/api/projects", json={"name": "Secret"}
    )
    project_id = created.json()["id"]

    harness.as_user("carol")
    response = harness.client.get(
        f"/services/dm-platform-api/api/projects/{project_id}"
    )
    assert response.status_code == 404


def test_admin_can_grant_membership(harness) -> None:
    harness.seed_user("alice")
    harness.seed_user("admin", is_admin=True)
    bob_id = harness.seed_user("bob")

    harness.as_user("alice")
    created = harness.client.post(
        "/services/dm-platform-api/api/projects", json={"name": "A"}
    )
    project_id = created.json()["id"]

    harness.as_user("admin", is_admin=True)
    response = harness.client.put(
        f"/services/dm-platform-api/api/projects/{project_id}/members/{bob_id}",
        json={"access": "view"},
    )
    assert response.status_code == 200


def test_granting_membership_to_unknown_user_is_404(harness) -> None:
    harness.seed_user("alice")
    harness.as_user("alice")
    created = harness.client.post(
        "/services/dm-platform-api/api/projects", json={"name": "A"}
    )
    project_id = created.json()["id"]

    response = harness.client.put(
        f"/services/dm-platform-api/api/projects/{project_id}/members/"
        "00000000-0000-0000-0000-000000000000",
        json={"access": "view"},
    )
    assert response.status_code == 404
