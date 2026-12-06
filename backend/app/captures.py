"""Photo upload -> arm cut-out -> quality gate (lecturer only). Photos stay under private/, never served raw."""

import datetime as dt
import io
import json
import logging
import re
import secrets
import shutil
from pathlib import Path
from typing import Annotated

import cv2
import numpy as np
import pillow_heif
from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from manavein import quality
from manavein.cutout import cutout_array
from PIL import Image, ImageOps

from . import auth, storage

pillow_heif.register_heif_opener()
log = logging.getLogger(__name__)
router = APIRouter(dependencies=[Depends(auth.require_team)])

MAX_BYTES = 15 * 1024 * 1024
MAX_PIXELS = 40_000_000
WORK_LONG_SIDE = 2048  # cut-out output is 1024 px anyway; keeps a 12 MP photo fast
CAPTURE_ID = re.compile(r'[0-9a-f]{32}')
ARM_NOT_FOUND = 'Arm not found. Tap the skin of the inner elbow just below the tourniquet, then the fist.'
PROVIDER = 'hi3d.ai (Math Magic, China)'


def _kind(data: bytes) -> str | None:
    if data[:3] == b'\xff\xd8\xff':
        return 'jpeg'
    if data[:4] == b'\x89PNG':
        return 'png'
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return 'webp'
    if data[4:8] == b'ftyp' and data[8:12] in (b'heic', b'heix', b'mif1', b'msf1', b'hevc'):
        return 'heic'
    return None


def decode_photo(data: bytes) -> np.ndarray:
    """Checks magic bytes and pixel count, decodes, applies EXIF rotation, returns BGR (metadata dropped)."""
    if not _kind(data):
        raise HTTPException(400, 'Only JPEG, PNG, HEIC or WebP photos are accepted.')
    try:
        img = Image.open(io.BytesIO(data))
        if img.width * img.height > MAX_PIXELS:
            raise HTTPException(400, 'Photo is too large (max 40 megapixels).')
        img = ImageOps.exif_transpose(img).convert('RGB')
    except HTTPException:
        raise
    except Exception:
        log.info('photo decode failed', exc_info=True)
        raise HTTPException(400, 'The photo could not be read. Try taking it again.') from None
    return cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)


def _work_copy(bgr: np.ndarray) -> np.ndarray:
    f = WORK_LONG_SIDE / max(bgr.shape[:2])
    return cv2.resize(bgr, None, fx=f, fy=f, interpolation=cv2.INTER_AREA) if f < 1 else bgr


def captures_dir() -> Path:
    p = storage.private_dir() / 'captures'
    p.mkdir(exist_ok=True)
    return p


@router.post('/api/captures', dependencies=[Depends(auth.rate_limit('capture', 10))])
async def create_capture(
    photo: UploadFile,
    volunteer_code: Annotated[str, Form(pattern=r'^V-\d{3,}$')],
    captured_by: Annotated[str, Form(min_length=1, max_length=40)],
    public_ok: Annotated[bool, Form()],
    elbow_x: Annotated[float, Form(ge=0, le=1)],
    elbow_y: Annotated[float, Form(ge=0, le=1)],
    fist_x: Annotated[float, Form(ge=0, le=1)],
    fist_y: Annotated[float, Form(ge=0, le=1)],
):
    if not public_ok:
        raise HTTPException(400, 'The volunteer must agree to the public demo page before capture.')
    data = await photo.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, 'Photo is larger than 15 MB.')
    bgr = decode_photo(data)

    cid = secrets.token_hex(16)
    d = captures_dir() / cid
    d.mkdir()
    work = _work_copy(bgr)
    try:
        cut, mask, _ = cutout_array(work, (elbow_x, elbow_y), (fist_x, fist_y))
        q = quality.check(work, mask)
    except ValueError:
        q = {'passed': False, 'scores': {}, 'reasons': [ARM_NOT_FOUND]}
    storage.audit('capture', cid if q['passed'] else '-', volunteer=volunteer_code, passed=q['passed'])
    if not q['passed']:
        shutil.rmtree(d)  # a rejected photo is not kept and never uploaded
        return {'capture_id': None, 'passed': False, 'reasons': q['reasons'], 'scores': q['scores']}

    cv2.imwrite(str(d / 'photo.jpg'), bgr, [cv2.IMWRITE_JPEG_QUALITY, 95])  # re-encoded: no EXIF/GPS
    cv2.imwrite(str(d / 'cutout.png'), cut)
    today = dt.date.today()
    consent = {
        'volunteer_code': volunteer_code,
        'captured_by': captured_by,
        'version': 'v1.0',
        'date': today.isoformat(),
        'public_ok': True,
        'provider': PROVIDER,
        'photos_deleted_by': (today + dt.timedelta(days=30)).isoformat(),
    }
    (d / 'consent.json').write_text(json.dumps(consent, indent=1), encoding='utf-8')
    (d / 'quality.json').write_text(json.dumps(q, indent=1), encoding='utf-8')
    return {'capture_id': cid, 'passed': True, 'reasons': [], 'scores': q['scores']}


def _dir(capture_id: str) -> Path:
    d = captures_dir() / capture_id
    if not CAPTURE_ID.fullmatch(capture_id) or not d.is_dir():
        raise HTTPException(404)
    return d


@router.get('/api/captures/{capture_id}/cutout.png')
def cutout_preview(capture_id: str):
    return FileResponse(_dir(capture_id) / 'cutout.png', media_type='image/png')


def load(capture_id: str) -> dict:
    """For generate: the passed capture's cut-out path and consent record."""
    d = _dir(capture_id)
    q = json.loads((d / 'quality.json').read_text(encoding='utf-8'))
    if not q.get('passed'):
        raise HTTPException(400, 'Photo did not pass the quality check.')
    return {'dir': d, 'cutout': d / 'cutout.png', 'consent': json.loads((d / 'consent.json').read_text(encoding='utf-8'))}
