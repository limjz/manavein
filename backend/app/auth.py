"""Shared team passcode, checked server side on every lecturer route (owner chose passcode over accounts)."""

import hmac
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

from . import settings, storage

FAIL_LIMIT, FAIL_WINDOW_S = 5, 60
# ponytail: in-memory, per process; resets on restart. Fine for one Railway instance.
_hits: dict[str, deque] = defaultdict(deque)


def reset() -> None:
    _hits.clear()


def _ip(request: Request) -> str:
    fwd = request.headers.get('x-forwarded-for', '')
    return fwd.split(',')[0].strip() or (request.client.host if request.client else '?')


def _count(key: str, window_s: int) -> int:
    q, now = _hits[key], time.monotonic()
    while q and now - q[0] > window_s:
        q.popleft()
    return len(q)


def is_team(request: Request) -> bool:
    expected = settings.get().team_passcode
    given = request.headers.get('x-team-passcode', '')
    return bool(expected) and hmac.compare_digest(given.encode(), expected.encode())


def require_team(request: Request) -> None:
    key = 'authfail:' + _ip(request)
    if _count(key, FAIL_WINDOW_S) >= FAIL_LIMIT:
        raise HTTPException(429, 'Too many attempts. Wait a minute.')
    if not is_team(request):
        _hits[key].append(time.monotonic())
        storage.audit('auth_fail', request.url.path, who='anonymous')
        raise HTTPException(401, 'Team passcode required.')


def rate_limit(name: str, limit: int, per_s: int = 60):
    def dep(request: Request) -> None:
        key = f'{name}:{_ip(request)}'
        if _count(key, per_s) >= limit:
            raise HTTPException(429, 'Too many requests. Wait a minute.')
        _hits[key].append(time.monotonic())

    return dep
