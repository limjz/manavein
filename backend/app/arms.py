"""Lecturer edits an arm's overview, or adds an arm from an uploaded GLB."""

import datetime as dt
import json
import re
import secrets
import shutil
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile
from manavein.importer import apply_names, dump_meta, rebuild_catalog
from pydantic import ValidationError

from . import auth, glbcheck, jobs, storage
from .captures import PROVIDER
from .schemas import Overview, require_side

router = APIRouter(dependencies=[Depends(auth.require_team)])
ARM_ID = re.compile(r'arm-\d+')


@router.patch('/api/arms/{arm_id}')
def edit_overview(arm_id: str, ov: Overview):
    path = storage.models_dir() / arm_id / 'meta.json'
    if not ARM_ID.fullmatch(arm_id) or not path.is_file():
        raise HTTPException(404)
    meta = json.loads(path.read_text(encoding='utf-8'))
    changes = ov.model_dump(exclude_unset=True)
    meta.update(changes)
    if 'arm_side' in changes:
        apply_names(meta)  # cephalic and basilic follow the arm side
    path.write_text(dump_meta(meta), encoding='utf-8')
    rebuild_catalog(site=storage.root())
    storage.audit('edit', arm_id, fields=sorted(changes))
    return meta


@router.delete('/api/arms/{arm_id}')
def delete_arm(arm_id: str):
    """Removes the arm, its private consent folder and its source photo/GLB. Audit keeps no personal data."""
    arm = storage.models_dir() / arm_id
    if not ARM_ID.fullmatch(arm_id) or not arm.is_dir():
        raise HTTPException(404)
    priv = storage.private_dir().resolve()
    consent = priv / arm_id / 'consent.json'
    if consent.is_file():
        src = json.loads(consent.read_text(encoding='utf-8')).get('source')
        target = (priv / src).resolve() if src else priv
        if target != priv and target.is_relative_to(priv):
            shutil.rmtree(target) if target.is_dir() else target.unlink(missing_ok=True)
    shutil.rmtree(arm)
    shutil.rmtree(priv / arm_id, ignore_errors=True)
    rebuild_catalog(site=storage.root())
    storage.audit('delete', arm_id)
    return {'deleted': arm_id}


@router.post('/api/arms/upload', dependencies=[Depends(auth.rate_limit('upload', 3))])
async def upload_glb(
    glb: UploadFile,
    overview: Annotated[str, Form(max_length=5000)],
    volunteer_code: Annotated[str, Form(pattern=r'^V-\d{3,}$')],
    captured_by: Annotated[str, Form(min_length=1, max_length=40)],
    public_ok: Annotated[bool, Form()],
    from_front_photo: Annotated[bool, Form()] = True,
):
    if not public_ok:
        raise HTTPException(400, 'The volunteer must agree to the public demo page.')
    try:
        ov = Overview.model_validate_json(overview)
    except ValidationError:
        raise HTTPException(422, 'Some overview fields are invalid.') from None
    require_side(ov)
    data = await glb.read(glbcheck.MAX_BYTES + 1)
    try:
        glbcheck.validate(data)
    except ValueError as e:
        raise HTTPException(413 if len(data) > glbcheck.MAX_BYTES else 400, str(e)) from None
    up = storage.private_dir() / 'uploads'
    up.mkdir(exist_ok=True)
    path = up / f'{secrets.token_hex(16)}.glb'  # never the user's file name
    path.write_bytes(data)
    consent = {
        'volunteer_code': volunteer_code,
        'captured_by': captured_by,
        'public_ok': True,
        'version': 'v1.0',
        'date': dt.date.today().isoformat(),
        'provider': PROVIDER + ' (made on the website)',
        'source': f'uploads/{path.name}',
    }

    def work(step):
        step('tracing veins')
        arm_id = jobs.import_with(path, ov, front_from_photo=from_front_photo, model_type='uploaded', consent_record=consent)
        storage.audit('upload', arm_id, volunteer=volunteer_code)
        return arm_id

    return {'job_id': jobs.start(work)}
