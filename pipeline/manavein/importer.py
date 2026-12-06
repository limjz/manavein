"""Manual import (plan step 4A): GLB -> trace -> vein map -> sites -> site/models/<id>/ + catalog.json."""

import datetime as dt
import json
import logging
import re
import shutil
from pathlib import Path

import cv2
import numpy as np
import trimesh

from . import trace

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / 'site'
PRIVATE = ROOT / 'private'

SITE_INFO = {  # key: (zone, verdict, label)
    'A': ('inner_elbow', 'possible', 'Inner elbow'),
    'B': ('inner_elbow', 'possible', 'Inner elbow'),
    'C': ('forearm', 'possible', 'Mid forearm'),
    'D': ('near_wrist', 'avoid', 'Lower forearm, near the wrist'),
}


VESSELS = {  # name: (order, label)
    'median_cubital': (0, 'Median cubital vein'),
    'cephalic': (1, 'Cephalic vein'),
    'basilic': (2, 'Basilic vein'),
    'median_antebrachial': (3, 'Median antebrachial vein'),
}
THUMB = {'left': 1, 'right': -1}  # arm side -> sign of `off` on the thumb side (inner arm facing the viewer, elbow up)
ELBOW_VERDICT = {'median_cubital': 'good', 'cephalic': 'acceptable', 'basilic': 'last choice'}


def name_segment(seg, arm_side):
    """Name one traced segment from its position only. Returns None when position does not settle it."""
    thumb = THUMB.get(arm_side)
    off, band = seg['off'], seg['band']
    if band > 0.8:  # traces at the wrist are likely tendons (PLAN section 2)
        return None
    # median cubital: crosses the elbow from the thumb side (lower end) up towards the little-finger side
    if thumb and band < 0.35 and abs(off) <= 0.5 and seg['angle'] * thumb > 20:
        return 'median_cubital'
    if abs(off) > 0.25:
        if not thumb:
            return None  # cephalic and basilic cannot be told apart without the arm side
        return 'cephalic' if off * thumb > 0 else 'basilic'
    return 'median_antebrachial' if 0.35 <= band else None


def apply_names(meta):
    """(Re)names segments, groups them into vessels and updates sites A and B. Needs meta['vein_segments']."""
    segments = meta.get('vein_segments')
    if segments is None:
        return meta  # arm imported before veins were named
    for seg in segments:
        seg['name'] = name_segment(seg, meta['arm_side'])
    vessels = []
    for name, (_, label) in sorted(VESSELS.items(), key=lambda v: v[1][0]):
        parts = [s for s in segments if s['name'] == name]
        if parts:
            main = max(parts, key=lambda s: s['length'])
            vessels.append(
                {'name': name, 'label': label, 'anchor': main['anchor'], 'normal': main['normal'], 'segments': len(parts)}
            )
    meta['vessels'] = vessels
    by_id = {s['id']: s['name'] for s in segments}
    for site in meta['sites']:
        name = by_id.get(site.get('segment'))
        site['vessel'] = name
        zone_label = SITE_INFO[site['key']][2]
        site['label'] = f'{zone_label}: {VESSELS[name][1].lower()}' if name else f'{zone_label}: vein not named'
        if site['key'] in 'AB':
            site['verdict'] = ELBOW_VERDICT.get(name, 'possible')
    return meta


def next_id(models=SITE / 'models'):
    """Never reuses a deleted arm's id: browsers and model-viewer cache models by URL, so a reused id
    showed the deleted arm's model. models/.last_id keeps the highest id ever given out."""
    last = models / '.last_id'
    nums = [int(m.group(1)) for p in models.glob('arm-*') if (m := re.fullmatch(r'arm-(\d+)', p.name))]
    n = max([*nums, int(last.read_text()) if last.exists() else 0]) + 1
    models.mkdir(parents=True, exist_ok=True)
    last.write_text(str(n))
    return f'arm-{n:02d}'


def thumbnail(img, mask, size=480):
    ys, xs = np.where(mask)
    crop = img[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
    S = int(max(crop.shape[:2]) * 1.06)
    sq = np.full((S, S, 3), 255, np.uint8)
    oy, ox = (S - crop.shape[0]) // 2, (S - crop.shape[1]) // 2
    sq[oy : oy + crop.shape[0], ox : ox + crop.shape[1]] = crop
    return cv2.resize(sq, (size, size), interpolation=cv2.INTER_AREA)


def import_glb(
    glb,
    arm_id=None,
    title=None,
    desc='',
    side='unknown',
    difficulty='unrated',
    consent='',
    notes='',
    vein_signal=None,
    site=SITE,
    private=PRIVATE,
    log=logging.getLogger(__name__).info,
    sample=False,
    front_from_photo=True,
    model_type='flash',
    consent_record=None,
):
    """New arms start with a blank overview (title/desc/notes '') for the lecturer to fill in.
    status: 'ready', 'none' (no veins) or 'review' (< 5 segments: model may be rotated, labelled in the catalog)."""
    glb = Path(glb)
    site = Path(site)
    arm_id = arm_id or next_id(site / 'models')
    g = list(trimesh.load(glb).geometry.values())[0]
    if not hasattr(g.visual, 'material') or g.visual.material.baseColorTexture is None:
        raise ValueError(f'{glb}: no colour texture, cannot bake a vein map')
    if len(g.vertices) > 3_000_000:
        raise ValueError(f'{glb.name}: {len(g.vertices)} vertices, too many (max 3,000,000)')
    if max(g.visual.material.baseColorTexture.size) > 8192:
        raise ValueError(f'{glb.name}: texture larger than 8192 px')
    if len(g.faces) < 20_000:
        raise ValueError(f'{glb}: only {len(g.faces)} faces (< 20k), model too coarse')

    log(f'{arm_id}: rendering front ({len(g.faces)} faces)...')
    R = trace.render_front(g)
    keep, segments = trace.trace(R)
    log(f'{arm_id}: {segments} vein segments, {int(keep.sum())} px')
    S = trace.auto_sites(R, keep)
    if S['missing']:
        log(f'{arm_id}: no vein in band for site(s) {", ".join(S["missing"])} -- left out')

    out = site / 'models' / arm_id
    out.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(glb, out / 'model.glb')
    cv2.imwrite(str(out / 'veinmap.jpg'), trace.bake(trace.texture_bgr(g), R['uv'], keep), [cv2.IMWRITE_JPEG_QUALITY, 88])
    cv2.imwrite(str(out / 'thumb.jpg'), thumbnail(R['img'], R['mask']), [cv2.IMWRITE_JPEG_QUALITY, 85])
    dbg = Path(private) / arm_id
    dbg.mkdir(parents=True, exist_ok=True)  # review images stay off the site
    cv2.imwrite(str(dbg / 'auto_sites.jpg'), cv2.resize(S['debug'], (800, 800)))

    today = dt.date.today()
    meta = {
        'id': arm_id,
        'title': title or '',
        'desc': desc,
        'created': today.isoformat(),
        'arm_side': side,
        'tourniquet': True,
        'fist': True,
        'difficulty': difficulty,
        'status': 'none' if segments == 0 else 'review' if segments < 5 else 'ready',
        'sample': sample,
        'views_used': ['front'],
        'hi3d_model_type': model_type,
        'cutout_method': 'skin-grabcut-v1',
        'coverage': {
            'front': 'photo' if front_from_photo else 'generated',
            'left': 'generated',
            'right': 'generated',
            'back': 'generated',
        },
        'vein_signal': vein_signal,
        'segments': segments,
        'elbow_y': S['elbowY'],
        'wrist_y': S['wristY'],
        'vein_points': S['veins'],
        'vein_segments': S['segments'],
        'edges': S['edges'],
        'guides': S['guides'],
        'model': 'model.glb',
        'veinmap': 'veinmap.jpg',
        'thumb': 'thumb.jpg',
        'sites': [
            {
                'key': k,
                'position': p,
                'normal': n,
                'zone': SITE_INFO[k][0],
                'verdict': SITE_INFO[k][1],
                'label': SITE_INFO[k][2],
                'segment': S['site_segment'][k],
            }
            for k, (p, n) in sorted(S['sites'].items())
        ],
        'missing_sites': S['missing'],
        'palpation_checked': False,
        'notes': notes,
    }
    apply_names(meta)
    (out / 'meta.json').write_text(dump_meta(meta), encoding='utf-8')
    (dbg / 'consent.json').write_text(
        json.dumps(
            {  # private only: the public site never sees consent details
                'arm_id': arm_id,
                'volunteer_code': consent,
                'version': 'v1.0',
                'date': today.isoformat(),
                'provider': 'hi3d.ai (Math Magic, China)',
                'photos_deleted_by': (today + dt.timedelta(days=30)).isoformat(),
                **(consent_record or {}),
            },
            indent=1,
        ),
        encoding='utf-8',
    )
    rebuild_catalog(site)
    log(f'{arm_id}: wrote {out}; review {dbg / "auto_sites.jpg"}')
    return meta


def dump_meta(meta):
    """Indented JSON, but each [x, y, z] on one line so sites stay easy to edit by hand."""
    return re.sub(r'\[\s+([-\d.e,\s]+?)\s+\]', lambda m: '[' + re.sub(r'\s+', ' ', m.group(1)) + ']', json.dumps(meta, indent=1))


SUMMARY = ('id', 'title', 'desc', 'difficulty', 'status', 'arm_side', 'created', 'segments', 'sample')


def rebuild_catalog(site=SITE):
    """catalog.json = summaries of every site/models/*/meta.json (re-run after hand-editing a meta.json)."""
    site = Path(site)
    arms = []
    for p in sorted((site / 'models').glob('*/meta.json')):
        m = json.loads(p.read_text(encoding='utf-8'))
        arms.append({**{k: m.get(k) for k in SUMMARY}, 'thumb': f'models/{m["id"]}/{m["thumb"]}'})
    (site / 'catalog.json').write_text(json.dumps({'arms': arms}, indent=1), encoding='utf-8')
    return arms
