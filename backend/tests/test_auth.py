from conftest import PASS


def test_check_ok(client):
    assert client.post('/api/auth/check', headers=PASS).json() == {'ok': True}


def test_check_wrong(client):
    r = client.post('/api/auth/check', headers={'X-Team-Passcode': 'nope'})
    assert r.status_code == 401 and r.json() == {'error': 'Team passcode required.'}


def test_check_missing(client):
    assert client.post('/api/auth/check').status_code == 401


def test_check_rate_limited(client):
    codes = [client.post('/api/auth/check', headers={'X-Team-Passcode': 'nope'}).status_code for _ in range(6)]
    assert codes[:5] == [401] * 5 and codes[5] == 429
    # even the right passcode is refused while locked out
    assert client.post('/api/auth/check', headers=PASS).status_code == 429


def test_empty_passcode_env_refuses(client, monkeypatch):
    monkeypatch.setenv('TEAM_PASSCODE', '')
    assert client.post('/api/auth/check', headers={'X-Team-Passcode': ''}).status_code == 401
