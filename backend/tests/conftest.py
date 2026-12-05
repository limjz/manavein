import pytest
from fastapi.testclient import TestClient

PASS = {'X-Team-Passcode': 'test-pass'}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('STORAGE_DIR', str(tmp_path))
    monkeypatch.setenv('TEAM_PASSCODE', 'test-pass')
    monkeypatch.setenv('HI3D_PROVIDER', 'mock')
    from backend.app import main

    if hasattr(main, 'reset_state'):
        main.reset_state()
    with TestClient(main.app) as c:
        yield c
