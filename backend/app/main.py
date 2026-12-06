"""ManaVein live-demo app: serves site/ and the lecturer API. Run: uvicorn backend.app.main:app (PYTHONPATH=.:pipeline)."""

import logging
import re
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from manavein.importer import rebuild_catalog
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import arms, auth, captures, cases, jobs, storage

log = logging.getLogger('manavein')
logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s: %(message)s')

CSP = (
    "default-src 'self'; script-src 'self' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; "
    "img-src 'self' blob: data:; connect-src 'self' blob: data:; worker-src blob:"
)
ARM_ID = re.compile(r'arm-\d+')
SERVED = {
    'meta.json': 'application/json',
    'model.glb': 'model/gltf-binary',
    'veinmap.jpg': 'image/jpeg',
    'thumb.jpg': 'image/jpeg',
}


@asynccontextmanager
async def lifespan(app):
    storage.seed_from_repo()
    storage.backfill_from_repo()
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware('http')
async def security_headers(request, call_next):
    resp = await call_next(request)
    resp.headers['Content-Security-Policy'] = CSP
    resp.headers['X-Content-Type-Options'] = 'nosniff'
    resp.headers['Referrer-Policy'] = 'same-origin'
    # revalidate every time (cheap 304 via ETag) so a deploy reaches browsers at once
    resp.headers.setdefault('Cache-Control', 'no-cache')
    return resp


def reset_state() -> None:
    auth.reset()
    jobs.reset()


@app.exception_handler(StarletteHTTPException)
async def http_error(request, exc):
    # Plain sentence for the client; anything without one gets a generic message.
    msg = exc.detail if isinstance(exc.detail, str) and exc.status_code != 404 else 'Not found.'
    return JSONResponse({'error': msg}, status_code=exc.status_code)


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    log.info('validation error on %s: %s', request.url.path, exc.errors())
    return JSONResponse({'error': 'Some fields are missing or invalid.'}, status_code=422)


@app.post('/api/auth/check', dependencies=[Depends(auth.require_team)])
def auth_check():
    return {'ok': True}


@app.get('/catalog.json')
def catalog(request: Request):
    # ponytail: re-reads every meta.json per request; fine for a few dozen arms
    arms = rebuild_catalog(site=storage.root())
    # 'review' arms (< 5 traced segments, model may be rotated) are shown to lecturers only, to check or delete
    if not auth.is_team(request):
        arms = [a for a in arms if a.get('status') != 'review']
    return JSONResponse({'arms': arms})


@app.get('/models/{arm_id}/{name}')
def model_file(arm_id: str, name: str):
    path = storage.models_dir() / arm_id / name
    if not ARM_ID.fullmatch(arm_id) or name not in SERVED or not path.is_file():
        raise HTTPException(404)
    return FileResponse(path, media_type=SERVED[name])


app.include_router(captures.router)
app.include_router(jobs.router)
app.include_router(arms.router)
app.include_router(cases.public)
app.include_router(cases.router)
app.mount('/', StaticFiles(directory=storage.REPO / 'site', html=True), name='site')
