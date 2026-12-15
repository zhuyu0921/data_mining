from pathlib import Path

PREFIX = '/services/dm-platform-api'


def test_session_identity_and_notebook_link(harness):
    response = harness.as_user('alice').client.get(PREFIX + '/api/session')
    assert response.status_code == 200
    assert response.json()['username'] == 'alice'
    assert response.json()['is_admin'] is False
    assert response.json()['notebook_url'] == '/hub/user-redirect/lab'
    assert response.json()['id']
    assert 'token' not in response.text


def test_session_admin_role_is_server_derived(harness):
    response = harness.as_user('admin', is_admin=True).client.get(PREFIX + '/api/session')
    assert response.status_code == 200
    assert response.json()['is_admin'] is True


def test_service_root_redirects_to_workbench(harness):
    response = harness.client.get(PREFIX + '/', follow_redirects=False)
    assert response.status_code in (302, 307)
    assert response.headers['location'] == PREFIX + '/workbench/'


def test_workbench_missing_build_is_explicit(harness, monkeypatch, tmp_path):
    monkeypatch.setenv('WORKBENCH_DIST', str(tmp_path))
    assert harness.client.get(PREFIX + '/workbench/').status_code == 503


def test_workbench_serves_only_build_assets(harness, monkeypatch, tmp_path):
    dist = tmp_path / 'dist'
    dist.mkdir()
    (dist / 'index.html').write_text('<h1>DataMine</h1>')
    (dist / 'assets').mkdir()
    (dist / 'assets' / 'entry.js').write_text('console.log("app");')
    (tmp_path / 'private.txt').write_text('secret')
    (dist / 'escape.txt').symlink_to(tmp_path / 'private.txt')
    monkeypatch.setenv('WORKBENCH_DIST', str(dist))
    response = harness.client.get(PREFIX + '/workbench/')
    assert response.status_code == 200
    assert 'DataMine' in response.text
    assert 'no-cache' in response.headers['cache-control']
    assert response.headers['x-content-type-options'] == 'nosniff'
    assert harness.client.get(PREFIX + '/workbench/assets/entry.js').status_code == 200
    assert harness.client.get(PREFIX + '/workbench/assets/missing.js').status_code == 404
    assert harness.client.get(PREFIX + '/workbench/escape.txt').status_code == 404
    assert harness.client.get(PREFIX + '/workbench/%2e%2e/private.txt').status_code == 404
    assert harness.client.get(PREFIX + '/api/not-found').status_code == 404


def test_hub_default_entry_does_not_spawn_notebook():
    config = (Path(__file__).parents[3] / 'jupyterhub' / 'jupyterhub_config.py').read_text()
    assert 'c.JupyterHub.default_url = "/services/dm-platform-api/workbench/"' in config
