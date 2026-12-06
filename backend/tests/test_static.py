def test_catalog_lists_seeded_arms(client):
    r = client.get('/catalog.json')
    assert r.status_code == 200
    assert [a['id'] for a in r.json()['arms']] == ['arm-01', 'arm-04']


def test_model_file_served(client):
    r = client.get('/models/arm-04/model.glb')
    assert r.status_code == 200 and r.content[:4] == b'glTF'
    assert r.headers['content-type'] == 'model/gltf-binary'


def test_private_and_traversal_refused(client):
    for url in (
        '/models/arm-04/../../private/x',
        '/models/arm-04/consent.json',
        '/private/arm-04/consent.json',
        '/models/..%2F..%2Fprivate/meta.json',
    ):
        assert client.get(url).status_code == 404, url


def test_security_headers(client):
    r = client.get('/')
    assert r.status_code == 200
    assert "script-src 'self' https://cdn.jsdelivr.net" in r.headers['content-security-policy']
    assert r.headers['x-content-type-options'] == 'nosniff'
    assert r.headers['referrer-policy'] == 'same-origin'


def test_pages_revalidate(client):
    assert client.get('/app.js').headers['cache-control'] == 'no-cache'


def test_review_arms_listed_for_lecturers_only(client):
    import json

    from conftest import PASS

    from backend.app import storage

    path = storage.models_dir() / 'arm-01' / 'meta.json'
    meta = json.loads(path.read_text(encoding='utf-8'))
    path.write_text(json.dumps({**meta, 'status': 'review'}), encoding='utf-8')
    ids = lambda r: [a['id'] for a in r.json()['arms']]  # noqa: E731
    assert 'arm-01' not in ids(client.get('/catalog.json'))
    assert 'arm-01' not in ids(client.get('/catalog.json', headers={'X-Team-Passcode': 'wrong'}))
    lect = client.get('/catalog.json', headers=PASS)
    assert 'arm-01' in ids(lect) and next(a for a in lect.json()['arms'] if a['id'] == 'arm-01')['status'] == 'review'
