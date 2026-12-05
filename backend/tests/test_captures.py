import io

import cv2
from conftest import PASS
from PIL import Image
from synth import ELBOW, FIST, arm_photo


def jpeg(img, exif=False):
    pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
    buf = io.BytesIO()
    if exif:
        ex = Image.Exif()
        ex[0x010F] = 'PhoneMaker'  # Make
        ex[0x8825] = {2: (3.0, 8.0, 0.0)}  # GPS block
        pil.save(buf, 'JPEG', exif=ex)
    else:
        pil.save(buf, 'JPEG')
    return buf.getvalue()


def form(**over):
    f = {
        'volunteer_code': 'V-005',
        'captured_by': 'JZ',
        'public_ok': 'true',
        'elbow_x': ELBOW[0],
        'elbow_y': ELBOW[1],
        'fist_x': FIST[0],
        'fist_y': FIST[1],
    }
    f.update(over)
    return {k: v for k, v in f.items() if v is not None}


def post(client, data=None, photo=None, headers=PASS, **over):
    files = {'photo': ('p.jpg', photo if photo is not None else jpeg(arm_photo()), 'image/jpeg')}
    return client.post('/api/captures', data=data or form(**over), files=files, headers=headers)


def test_capture_requires_passcode(client):
    assert post(client, headers={}).status_code == 401


def test_no_consent_refused(client):
    assert post(client, volunteer_code=None).status_code == 422
    r = post(client, public_ok='false')
    assert r.status_code == 400 and 'public' in r.json()['error']


def test_name_not_code_refused(client):
    assert post(client, volunteer_code='John').status_code == 422


def test_not_an_image_refused(client):
    assert post(client, photo=b'%PDF-1.4 hello').status_code == 400


def test_too_big_refused(client):
    assert post(client, photo=b'\xff\xd8\xff' + b'\0' * (15 * 1024 * 1024 - 2)).status_code == 413


def test_large_jpeg_ok(client, tmp_path):
    r = post(client, photo=jpeg(arm_photo(w=4000, h=3000), exif=True))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body['passed'] is True and len(body['capture_id']) == 32
    stored = tmp_path / 'private' / 'captures' / body['capture_id'] / 'photo.jpg'
    assert len(Image.open(stored).getexif()) == 0


def test_tap_off_arm(client, tmp_path):
    r = post(client, elbow_x=0.02, elbow_y=0.02)
    assert r.status_code == 200
    assert r.json()['passed'] is False and r.json()['capture_id'] is None
    assert any(x.startswith('Arm not found') for x in r.json()['reasons'])
    assert not list((tmp_path / 'private' / 'captures').glob('*/photo.jpg'))  # nothing kept


def test_failed_gate_keeps_nothing(client, tmp_path):
    r = post(client, photo=jpeg(arm_photo(veins=False)))
    assert r.json()['passed'] is False
    assert not list((tmp_path / 'private' / 'captures').glob('*/photo.jpg'))


def test_cutout_preview_route(client):
    cid = post(client).json()['capture_id']
    r = client.get(f'/api/captures/{cid}/cutout.png', headers=PASS)
    assert r.status_code == 200 and r.headers['content-type'] == 'image/png'
    assert client.get(f'/api/captures/{cid}/cutout.png').status_code == 401
    assert client.get('/api/captures/nothex/cutout.png', headers=PASS).status_code == 404
