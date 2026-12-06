"""3D providers. Mock is the default and is free; Hi3dProvider spends real hi3d.ai credits (see docs/API.md)."""

import base64
import logging
import shutil
import time
from collections.abc import Callable
from pathlib import Path

import httpx

from . import storage
from .settings import Settings

log = logging.getLogger(__name__)
BASE = 'https://api.hitem3d.ai'
ERRORS = {
    40010000: 'The hi3d.ai keys were refused. Check HI3D_ACCESS_KEY and HI3D_SECRET_KEY on the server.',
    30010000: 'Not enough hi3d.ai credits on the account.',
    5001001: 'hi3d.ai could not generate this model (hi3d refunds the credits).',
    10031001: 'The cut-out is larger than hi3d.ai accepts (20 MB).',
}


class ProviderError(Exception):
    """Message is safe to show to the user."""


class MockProvider:
    """Free stand-in: returns the consented demo arm after a short delay."""

    def __init__(self, delay_s: float = 3):
        self.delay_s = delay_s

    def generate(self, image: Path, dest: Path, on_status: Callable[[str], None]) -> Path:
        on_status('generating (demo model)')
        time.sleep(self.delay_s)
        shutil.copyfile(storage.REPO / 'samples' / 'demo_arm.glb', dest)
        return dest


class Hi3dProvider:
    def __init__(self, s: Settings, client: httpx.Client | None = None, poll_s: float = 5, timeout_s: float = 600):
        self.s, self.poll_s, self.timeout_s = s, poll_s, timeout_s
        self.http = client or httpx.Client(timeout=60)

    def _call(self, method: str, url: str, **kw) -> dict:
        """One API call with up to 3 retries on 429/5xx; returns `data` or raises ProviderError. Never logs headers."""
        for attempt in range(4):
            try:
                r = self.http.request(method, url, **kw)
            except httpx.HTTPError as e:
                log.warning('hi3d %s %s failed: %s', method, url.split('?')[0], type(e).__name__)
                r = None
            if r is not None and r.status_code < 500 and r.status_code != 429:
                break
            if attempt < 3:
                time.sleep(min(2**attempt, 8) * (self.poll_s > 0))  # tests pass poll_s=0: no waiting
        if r is None:
            raise ProviderError('hi3d.ai could not be reached. Try again later.')
        try:
            j = r.json()
        except ValueError:
            j = {}
        code = str(j.get('code'))  # docs compare as a string: hi3d may send 200 or "200"
        if r.status_code >= 400 or code != '200':
            # hi3d's own code and message only: never headers or the request body
            log.warning('hi3d %s: HTTP %s, code %s: %s', url.split('?')[0], r.status_code, code, j.get('msg') or j.get('message'))
            known = ERRORS.get(int(code)) if code.isdigit() else None
            raise ProviderError(known or f'hi3d.ai refused the request (HTTP {r.status_code}, code {code}).')
        return j.get('data') or {}

    def generate(self, image: Path, dest: Path, on_status: Callable[[str], None]) -> Path:
        basic = base64.b64encode(f'{self.s.hi3d_access_key}:{self.s.hi3d_secret_key}'.encode()).decode()
        token = self._call(
            'POST',
            f'{BASE}/open-api/v1/auth/token',
            headers={'Authorization': f'Basic {basic}', 'Content-Type': 'application/json'},
        )['accessToken']
        auth = {'Authorization': f'Bearer {token}'}
        on_status('uploading cut-out to hi3d.ai')
        fields = {'request_type': '3', 'model': self.s.hi3d_model, 'resolution': self.s.hi3d_resolution, 'format': '2'}
        task = self._call(
            'POST',
            f'{BASE}/open-api/v1/submit-task',
            headers=auth,
            data=fields,
            files={'images': ('cutout.png', image.read_bytes(), 'image/png')},
        )['task_id']
        log.info('hi3d task submitted: %s', task)
        deadline = time.monotonic() + self.timeout_s
        while True:
            d = self._call('GET', f'{BASE}/open-api/v1/query-task', headers=auth, params={'task_id': task})
            state = d.get('state')
            if state == 'success':
                break
            if state == 'failed':
                raise ProviderError('hi3d.ai could not generate this model (hi3d refunds the credits).')
            if time.monotonic() > deadline:
                raise ProviderError('hi3d.ai did not finish within 10 minutes.')
            on_status(f'hi3d.ai: {state}')
            time.sleep(self.poll_s)
        on_status('downloading model')
        r = self.http.get(d['url'])  # URL valid for one hour
        if r.status_code != 200 or r.content[:4] != b'glTF':
            raise ProviderError('The model from hi3d.ai could not be downloaded.')
        dest.write_bytes(r.content)
        return dest


def get(s: Settings, real: bool):
    if not real:
        return MockProvider()
    if s.provider != 'hi3d' or not all(
        (s.hi3d_access_key, s.hi3d_secret_key, s.hi3d_model, s.hi3d_resolution, s.hi3d_credits_per_run)
    ):
        raise ProviderError('Real 3D generation is not set up.')
    return Hi3dProvider(s)
