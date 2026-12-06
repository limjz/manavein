import json
import struct

from conftest import PASS
from test_jobs import wait

from backend.app.storage import REPO


def make_glb(doc: dict) -> bytes:
    js = json.dumps(doc).encode()
    js += b' ' * (-len(js) % 4)
    body = struct.pack('<II', len(js), 0x4E4F534A) + js
    return b'glTF' + struct.pack('<II', 2, 12 + len(body)) + body


TEXTURED = {'asset': {'version': '2.0'}, 'materials': [{'pbrMetallicRoughness': {'baseColorTexture': {'index': 0}}}]}


def upload(client, glb: bytes, headers=PASS, **over):
    data = {
        'overview': json.dumps({'title': 'Arm 06: uploaded', 'notes': 'Look at the split.', 'arm_side': 'left'}),
        'volunteer_code': 'V-006',
        'captured_by': 'JZ',
        'public_ok': 'true',
        'from_front_photo': 'true',
        **over,
    }
    return client.post('/api/arms/upload', data=data, files={'glb': ('a.glb', glb, 'model/gltf-binary')}, headers=headers)


def test_edit_requires_passcode(client):
    assert client.patch('/api/arms/arm-04', json={'title': 'x'}).status_code == 401


def test_edit_unknown_arm(client):
    assert client.patch('/api/arms/arm-99', json={'title': 'x'}, headers=PASS).status_code == 404


def test_edit_bad_id(client):
    # '..' is resolved before routing, so it never reaches the arms route (405 from the static site): refused either way
    assert client.patch('/api/arms/..%2Fx', json={'title': 'x'}, headers=PASS).status_code in (404, 405)
    assert client.patch('/api/arms/evil', json={'title': 'x'}, headers=PASS).status_code == 404


def test_edit_bad_value(client):
    assert client.patch('/api/arms/arm-04', json={'difficulty': 'super'}, headers=PASS).status_code == 422
    assert client.patch('/api/arms/arm-04', json={'title': 'x' * 121}, headers=PASS).status_code == 422
    assert client.patch('/api/arms/arm-04', json={'consent_code': 'V-1'}, headers=PASS).status_code == 422


def test_edit_saves(client):
    r = client.patch('/api/arms/arm-04', json={'title': 'New title', 'notes': 'n', 'palpation_checked': True}, headers=PASS)
    assert r.status_code == 200
    meta = client.get('/models/arm-04/meta.json').json()
    assert (meta['title'], meta['notes'], meta['palpation_checked']) == ('New title', 'n', True)
    assert meta['segments'] == 15  # untouched fields stay
    titles = {a['id']: a['title'] for a in client.get('/catalog.json').json()['arms']}
    assert titles['arm-04'] == 'New title'


def test_upload_requires_passcode(client):
    assert upload(client, make_glb(TEXTURED), headers={}).status_code == 401


def test_upload_not_glb(client):
    assert upload(client, b'PK\x03\x04zipfile').status_code == 400


def test_upload_external_uri(client):
    doc = {**TEXTURED, 'buffers': [{'uri': 'http://x/y.bin', 'byteLength': 4}]}
    r = upload(client, make_glb(doc))
    assert r.status_code == 400 and 'external' in r.json()['error']


def test_upload_no_texture(client):
    r = upload(client, make_glb({'asset': {'version': '2.0'}, 'materials': [{}]}))
    assert r.status_code == 400 and 'texture' in r.json()['error']


def test_upload_bad_overview(client):
    assert upload(client, make_glb(TEXTURED), overview='{"difficulty": "super"}').status_code == 422


def test_upload_requires_arm_side(client):
    r = upload(client, make_glb(TEXTURED), overview='{"title": "x"}')
    assert r.status_code == 422 and 'left or right' in r.json()['error']


def test_edit_side_renames_veins(client):
    j = wait(client, upload(client, (REPO / 'samples' / 'demo_arm.glb').read_bytes()).json()['job_id'])
    url = f'/api/arms/{j["arm_id"]}'

    def site_a(side):
        return client.patch(url, json={'arm_side': side}, headers=PASS).json()['sites'][0]['vessel']

    assert (site_a('left'), site_a('right'), site_a('unknown')) == ('basilic', 'cephalic', None)


def test_upload_demo_glb(client):
    r = upload(client, (REPO / 'samples' / 'demo_arm.glb').read_bytes())
    assert r.status_code == 200, r.text
    j = wait(client, r.json()['job_id'])
    assert j['state'] == 'done', j
    meta = client.get(f'/models/{j["arm_id"]}/meta.json').json()
    assert (meta['title'], meta['notes'], meta['segments'], meta['sample']) == (
        'Arm 06: uploaded',
        'Look at the split.',
        15,
        False,
    )


def test_delete_requires_passcode(client):
    assert client.delete('/api/arms/arm-04').status_code == 401


def test_delete_unknown(client):
    assert client.delete('/api/arms/arm-99', headers=PASS).status_code == 404


def test_delete_uploaded_removes_everything(client):
    from backend.app import storage

    j = wait(client, upload(client, (REPO / 'samples' / 'demo_arm.glb').read_bytes()).json()['job_id'])
    arm = j['arm_id']
    assert list((storage.private_dir() / 'uploads').iterdir())
    assert client.delete(f'/api/arms/{arm}', headers=PASS).status_code == 200
    assert client.get(f'/models/{arm}/meta.json').status_code == 404
    assert arm not in {a['id'] for a in client.get('/catalog.json').json()['arms']}
    assert not (storage.private_dir() / arm).exists()
    assert not list((storage.private_dir() / 'uploads').iterdir())
    assert 'V-006' not in (storage.root() / 'audit.log').read_text().splitlines()[-1]


def test_deleted_seed_arm_stays_deleted(client):
    from backend.app import storage

    assert client.delete('/api/arms/arm-04', headers=PASS).status_code == 200
    storage.seed_from_repo()  # what a restart does
    assert not (storage.models_dir() / 'arm-04').exists()
