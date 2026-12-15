from dm_platform.config import settings


def _owner_project(harness):
    harness.seed_user("alice")
    harness.as_user("alice")
    response = harness.client.post(
        "/services/dm-platform-api/api/projects", json={"name": "shared"}
    )
    assert response.status_code == 201
    return response.json()["id"]


def _upload(harness, project_id, filename="report.csv", content=b"a,b\n1,2\n"):
    return harness.client.post(
        f"/services/dm-platform-api/api/projects/{project_id}/datasets",
        files={"file": (filename, content, "text/csv")},
    )


def test_upload_and_download(harness, monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(settings, "storage_root", str(tmp_path))
    project_id = _owner_project(harness)

    uploaded = _upload(harness, project_id)

    assert uploaded.status_code == 201
    body = uploaded.json()
    assert body["name"] == "report.csv"
    assert body["size_bytes"] == 8
    dataset_id = body["id"]

    metadata = harness.client.get(
        f"/services/dm-platform-api/api/datasets/{dataset_id}"
    )
    assert metadata.status_code == 200
    assert metadata.json()["name"] == "report.csv"

    content = harness.client.get(
        f"/services/dm-platform-api/api/datasets/{dataset_id}/content"
    )
    assert content.status_code == 200
    assert content.content == b"a,b\n1,2\n"


def test_upload_requires_edit_access(harness, monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(settings, "storage_root", str(tmp_path))
    project_id = _owner_project(harness)
    bob_id = harness.seed_user("bob")
    harness.client.put(
        f"/services/dm-platform-api/api/projects/{project_id}/members/{bob_id}",
        json={"access": "view"},
    )

    harness.as_user("bob")
    response = _upload(harness, project_id)

    assert response.status_code == 403


def test_download_requires_project_access(harness, monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(settings, "storage_root", str(tmp_path))
    project_id = _owner_project(harness)
    uploaded = _upload(harness, project_id)
    dataset_id = uploaded.json()["id"]
    harness.seed_user("carol")

    harness.as_user("carol")
    content = harness.client.get(
        f"/services/dm-platform-api/api/datasets/{dataset_id}/content"
    )

    assert content.status_code == 404


def test_upload_sanitizes_traversal_filename(harness, monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(settings, "storage_root", str(tmp_path))
    project_id = _owner_project(harness)

    uploaded = harness.client.post(
        f"/services/dm-platform-api/api/projects/{project_id}/datasets",
        files={"file": ("../../evil.txt", b"data", "text/plain")},
    )

    assert uploaded.status_code == 201
    assert uploaded.json()["name"] == "evil.txt"
    assert not (tmp_path.parent / "evil.txt").exists()


def test_upload_size_limit_cleans_partial_file(harness, monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(settings, "storage_root", str(tmp_path))
    monkeypatch.setattr(settings, "max_upload_size", 5)
    project_id = _owner_project(harness)

    uploaded = harness.client.post(
        f"/services/dm-platform-api/api/projects/{project_id}/datasets",
        files={"file": ("big.txt", b"x" * 20, "text/plain")},
    )

    assert uploaded.status_code == 413
    assert not any(path.is_file() for path in tmp_path.rglob("*"))
