import base64
import logging

import httpx
import pytest

from backend.app import providers, settings

GLB = b'glTF\x02\x00\x00\x00rest-of-model'


def cfg(monkeypatch, **over):
    env = {
        'HI3D_PROVIDER': 'hi3d',
        'HI3D_ACCESS_KEY': 'AK-secret-1',
        'HI3D_SECRET_KEY': 'SK-secret-2',
        'HI3D_MODEL': 'hitem3dv2.1',
        'HI3D_RESOLUTION': '1536fast',
        'HI3D_CREDITS_PER_RUN': '25',
    }
    env.update(over)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    return settings.get()


def fake_api(states=('queueing', 'processing', 'success'), submit_code=200, seen=None):
    states = list(states)
    seen = seen if seen is not None else {}

    def handler(req: httpx.Request):
        p = req.url.path
        if p == '/open-api/v1/auth/token':
            seen['basic'] = req.headers['authorization']
            return httpx.Response(200, json={'code': 200, 'data': {'accessToken': 'TOKEN-xyz', 'tokenType': 'Bearer'}})
        if p == '/open-api/v1/submit-task':
            seen['bearer'] = req.headers['authorization']
            seen['body'] = req.content
            if submit_code != 200:
                return httpx.Response(200, json={'code': submit_code, 'msg': 'balance is not enough'})
            return httpx.Response(200, json={'code': 200, 'data': {'task_id': 'T1'}})
        if p == '/open-api/v1/query-task':
            st = states.pop(0) if len(states) > 1 else states[0]
            data = {'task_id': 'T1', 'state': st}
            if st == 'success':
                data['url'] = 'https://files.example/model.glb'
            return httpx.Response(200, json={'code': 200, 'data': data})
        if req.url.host == 'files.example':
            return httpx.Response(200, content=GLB)
        return httpx.Response(404)

    return httpx.Client(transport=httpx.MockTransport(handler)), seen


def run(s, client, tmp_path, **kw):
    img = tmp_path / 'cutout.png'
    img.write_bytes(b'\x89PNG fake')
    p = providers.Hi3dProvider(s, client=client, poll_s=0, **kw)
    return p.generate(img, tmp_path / 'out.glb', lambda st: None)


def test_hi3d_happy_path(monkeypatch, tmp_path):
    s = cfg(monkeypatch)
    client, seen = fake_api()
    out = run(s, client, tmp_path)
    assert out.read_bytes() == GLB
    assert seen['basic'] == 'Basic ' + base64.b64encode(b'AK-secret-1:SK-secret-2').decode()
    assert seen['bearer'] == 'Bearer TOKEN-xyz'
    body = seen['body']
    for field, value in ((b'request_type', b'3'), (b'format', b'2'), (b'model', b'hitem3dv2.1'), (b'resolution', b'1536fast')):
        assert b'name="' + field + b'"\r\n\r\n' + value in body
    assert b'name="images"' in body


def test_hi3d_failed_state(monkeypatch, tmp_path):
    client, _ = fake_api(states=('processing', 'failed'))
    with pytest.raises(providers.ProviderError):
        run(cfg(monkeypatch), client, tmp_path)


def test_hi3d_business_error(monkeypatch, tmp_path):
    client, _ = fake_api(submit_code=30010000)
    with pytest.raises(providers.ProviderError, match='credits'):
        run(cfg(monkeypatch), client, tmp_path)


def test_hi3d_code_as_string(monkeypatch, tmp_path):
    def handler(req: httpx.Request):
        data = {'accessToken': 'T', 'task_id': 'T1', 'state': 'success', 'url': 'https://files.example/m.glb'}
        if req.url.host == 'files.example':
            return httpx.Response(200, content=GLB)
        return httpx.Response(200, json={'code': '200', 'data': data})

    out = run(cfg(monkeypatch), httpx.Client(transport=httpx.MockTransport(handler)), tmp_path)
    assert out.read_bytes() == GLB


def test_hi3d_bad_keys(monkeypatch, tmp_path):
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={'code': 40010000, 'msg': 'x'})))
    with pytest.raises(providers.ProviderError, match='keys were refused'):
        run(cfg(monkeypatch), client, tmp_path)


def test_hi3d_http_401(monkeypatch, tmp_path):
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(401, json={'code': 401, 'msg': 'x'})))
    with pytest.raises(providers.ProviderError, match='HTTP 401'):
        run(cfg(monkeypatch), client, tmp_path)


def test_hi3d_timeout(monkeypatch, tmp_path):
    client, _ = fake_api(states=('processing',))
    with pytest.raises(providers.ProviderError, match='did not finish'):
        run(cfg(monkeypatch), client, tmp_path, timeout_s=0.01)


def test_key_not_logged(monkeypatch, tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    client, _ = fake_api()
    run(cfg(monkeypatch), client, tmp_path)
    for secret in ('AK-secret-1', 'SK-secret-2', 'TOKEN-xyz'):
        assert secret not in caplog.text


def test_mock_returns_demo_glb(tmp_path):
    out = providers.MockProvider(delay_s=0).generate(tmp_path / 'x.png', tmp_path / 'm.glb', lambda st: None)
    assert out.read_bytes()[:4] == b'glTF'


def test_get_real_not_configured(monkeypatch):
    with pytest.raises(providers.ProviderError, match='not set up'):
        providers.get(cfg(monkeypatch, HI3D_MODEL=''), real=True)
    with pytest.raises(providers.ProviderError, match='not set up'):
        providers.get(cfg(monkeypatch, HI3D_PROVIDER='mock'), real=True)
    assert isinstance(providers.get(cfg(monkeypatch), real=False), providers.MockProvider)
