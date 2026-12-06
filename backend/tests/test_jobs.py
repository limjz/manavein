import json
import threading
import time

import pytest
from conftest import PASS
from test_captures import post

from backend.app import providers

HI3D_ENV = {
    'HI3D_PROVIDER': 'hi3d',
    'HI3D_ACCESS_KEY': 'ak',
    'HI3D_SECRET_KEY': 'sk',
    'HI3D_MODEL': 'hitem3dv2.1',
    'HI3D_RESOLUTION': '1536fast',
    'HI3D_CREDITS_PER_RUN': '25',
}


@pytest.fixture
def fast_mock(monkeypatch):
    real = providers.MockProvider
    monkeypatch.setattr(providers, 'MockProvider', lambda: real(delay_s=0))


@pytest.fixture
def hi3d(monkeypatch):
    for k, v in HI3D_ENV.items():
        monkeypatch.setenv(k, v)


def capture(client):
    cid = post(client).json()['capture_id']
    assert cid
    return cid


def wait(client, job_id, timeout=120):
    end = time.time() + timeout
    while time.time() < end:
        j = client.get(f'/api/jobs/{job_id}', headers=PASS).json()
        if j['state'] != 'running':
            return j
        time.sleep(0.3)
    raise AssertionError('job did not finish')


def gen(client, cid, headers=PASS, **body):
    body.setdefault('overview', {'arm_side': 'left'})
    return client.post('/api/generate', json={'capture_id': cid, **body}, headers=headers)


def test_mock_generate_end_to_end(client, fast_mock):
    cid = capture(client)
    r = gen(client, cid, overview={'title': 'Arm 05: demo', 'difficulty': 'easy', 'arm_side': 'left'})
    assert r.status_code == 200, r.text
    j = wait(client, r.json()['job_id'])
    assert j['state'] == 'done', j
    meta = client.get(f'/models/{j["arm_id"]}/meta.json').json()
    assert meta['sample'] is True and meta['title'] == 'Arm 05: demo' and meta['difficulty'] == 'easy'
    assert meta['desc'] == '' and meta['segments'] == 15
    assert j['arm_id'] in [a['id'] for a in client.get('/catalog.json').json()['arms']]


def test_generate_requires_passcode(client):
    cid = capture(client)
    assert gen(client, cid, headers={}).status_code == 401


@pytest.mark.parametrize('overview', [{}, {'arm_side': 'unknown'}])
def test_generate_requires_arm_side(client, overview):
    r = gen(client, capture(client), overview=overview)
    assert r.status_code == 422 and 'left or right' in r.json()['error']


def test_failed_gate_refused(client):
    assert gen(client, '0' * 32).status_code == 404


def test_real_requires_confirm(client, hi3d):
    r = gen(client, capture(client), real=True, confirm='yes')
    assert r.status_code == 400 and 'GENERATE' in r.json()['error']


def test_real_not_configured(client):
    r = gen(client, capture(client), real=True, confirm='GENERATE')
    assert r.status_code == 503


def test_real_low_credits(client, hi3d, tmp_path):
    (tmp_path / 'credits.json').write_text(json.dumps({'remaining': 40}))
    r = gen(client, capture(client), real=True, confirm='GENERATE')
    assert r.status_code == 402


def test_one_job_at_a_time(client, monkeypatch):
    gate = threading.Event()

    class Slow(providers.MockProvider):
        def generate(self, image, dest, on_status):
            gate.wait(10)
            return super().generate(image, dest, on_status)

    monkeypatch.setattr(providers, 'MockProvider', lambda: Slow(delay_s=0))
    cid = capture(client)
    first = gen(client, cid)
    assert first.status_code == 200
    second = gen(client, cid)
    gate.set()
    assert second.status_code == 409
    assert wait(client, first.json()['job_id'])['state'] == 'done'


def test_provider_failure_no_charge(client, hi3d, monkeypatch, tmp_path):
    def boom(self, image, dest, on_status):
        raise providers.ProviderError('hi3d.ai did not finish within 10 minutes.')

    monkeypatch.setattr(providers.Hi3dProvider, 'generate', boom)
    r = gen(client, capture(client), real=True, confirm='GENERATE')
    j = wait(client, r.json()['job_id'])
    assert j['state'] == 'failed' and 'did not finish' in j['error']
    assert client.get('/api/credits', headers=PASS).json()['remaining'] == 200


def test_credits_requires_passcode(client):
    assert client.get('/api/credits').status_code == 401
