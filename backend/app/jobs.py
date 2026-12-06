"""Background jobs (generate from a capture, import an uploaded GLB): one at a time, in-process thread."""

import json
import logging
import secrets
import threading
from collections.abc import Callable

from fastapi import APIRouter, Depends, HTTPException
from manavein.importer import import_glb

from . import auth, captures, providers, settings, storage
from .schemas import GenerateRequest, Overview, require_side

log = logging.getLogger(__name__)
router = APIRouter(dependencies=[Depends(auth.require_team)])
START_CREDITS = 200
# ponytail: jobs live in memory; a restart forgets running jobs (the arm folder is only written at the end)
_jobs: dict[str, dict] = {}
_lock = threading.Lock()


def reset() -> None:
    _jobs.clear()


def start(work: Callable[[Callable[[str], None]], str]) -> str:
    """Runs work(set_step) -> arm_id in a thread. 409 if another job is running."""
    with _lock:
        if any(j['state'] == 'running' for j in _jobs.values()):
            raise HTTPException(409, 'A model is already being generated. Wait for it to finish.')
        jid = secrets.token_hex(8)
        job = _jobs[jid] = {'state': 'running', 'step': 'starting', 'arm_id': None, 'error': None}

    def set_step(step: str) -> None:
        job['step'] = step

    def run() -> None:
        try:
            job['arm_id'] = work(set_step)
            job['state'], job['step'] = 'done', 'done'
        except (providers.ProviderError, ValueError) as e:
            log.warning('job %s failed: %s', jid, e)
            job['state'], job['error'] = 'failed', str(e)
        except Exception:
            log.exception('job %s crashed', jid)
            job['state'], job['error'] = 'failed', 'Something went wrong while building the model.'

    threading.Thread(target=run, daemon=True).start()
    return jid


def credits() -> dict:
    p = storage.root() / 'credits.json'
    return json.loads(p.read_text()) if p.exists() else {'remaining': START_CREDITS}


def _deduct(n: int) -> None:
    c = credits()
    c['remaining'] -= n
    (storage.root() / 'credits.json').write_text(json.dumps(c))


def import_with(glb, ov: Overview, **kw) -> str:
    meta = import_glb(
        glb,
        None,
        title=ov.title or '',
        desc=ov.desc or '',
        side=ov.arm_side or 'unknown',
        difficulty=ov.difficulty or 'unrated',
        notes=ov.notes or '',
        site=storage.root(),
        private=storage.private_dir(),
        **kw,
    )
    return meta['id']


@router.post('/api/generate', dependencies=[Depends(auth.rate_limit('generate', 3))])
def generate(req: GenerateRequest):
    require_side(req.overview)
    cap = captures.load(req.capture_id)
    s = settings.get()
    if req.real and req.confirm != 'GENERATE':
        raise HTTPException(400, 'Type GENERATE to confirm a real hi3d.ai run.')
    try:
        provider = providers.get(s, req.real)
    except providers.ProviderError as e:
        raise HTTPException(503, str(e)) from None
    per_run = s.hi3d_credits_per_run or 0
    if req.real and credits()['remaining'] - per_run < per_run:  # keep one run in reserve
        raise HTTPException(402, 'Not enough credits left (one run is kept in reserve).')
    vein_signal = json.loads((cap['dir'] / 'quality.json').read_text())['scores'].get('vein_signal')

    def work(step):
        glb = cap['dir'] / 'model.glb'
        provider.generate(cap['cutout'], glb, step)
        if req.real:
            _deduct(per_run)  # only after hi3d succeeded; failed runs are refunded by hi3d
        storage.audit('generate', req.capture_id, real=req.real, credits=per_run if req.real else 0)
        step('tracing veins')
        model_type = f'{s.hi3d_model}/{s.hi3d_resolution}' if req.real else 'mock'
        return import_with(
            glb,
            req.overview,
            vein_signal=vein_signal,
            sample=not req.real,
            model_type=model_type,
            consent_record={**cap['consent'], 'source': cap['dir'].relative_to(storage.private_dir()).as_posix()},
        )

    return {'job_id': start(work)}


@router.get('/api/jobs/{job_id}')
def job_status(job_id: str):
    if job_id not in _jobs:
        raise HTTPException(404)
    return _jobs[job_id]


@router.get('/api/credits')
def credit_status():
    s = settings.get()
    return {'remaining': credits()['remaining'], 'per_run': s.hi3d_credits_per_run, 'provider': s.provider}
