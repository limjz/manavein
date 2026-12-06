"""Volume layout: <STORAGE_DIR>/models/<arm-id>/ (served), <STORAGE_DIR>/private/ (never served), audit.log, credits.json."""

import datetime as dt
import json
import shutil
from pathlib import Path

from manavein.importer import apply_names, dump_meta

from . import settings

REPO = Path(__file__).resolve().parents[2]


def root() -> Path:
    p = settings.get().storage_dir
    p.mkdir(parents=True, exist_ok=True)
    return p


def models_dir() -> Path:
    p = root() / 'models'
    p.mkdir(exist_ok=True)
    return p


def private_dir() -> Path:
    p = root() / 'private'
    p.mkdir(exist_ok=True)
    return p


def seed_from_repo() -> None:
    """Copy the arms shipped in the repo onto the volume once; the volume is the source of truth after that
    (so a deleted sample arm does not come back on restart)."""
    marker = root() / '.seeded'
    if marker.exists():
        return
    for d in (REPO / 'site' / 'models').iterdir():
        if d.is_dir() and not (models_dir() / d.name).exists():
            shutil.copytree(d, models_dir() / d.name)
    marker.touch()


def backfill_from_repo() -> None:
    """Arms seeded before veins were named get the new vein data from the repo copy. Lecturer edits are kept."""
    for repo in (REPO / 'site' / 'models').iterdir():
        vol = models_dir() / repo.name
        if not (vol / 'meta.json').is_file():
            continue  # deleted arms stay deleted
        meta = json.loads((vol / 'meta.json').read_text(encoding='utf-8'))
        new = json.loads((repo / 'meta.json').read_text(encoding='utf-8'))
        # ids can be reused after a delete, so only the very same model may take the repo's vein data
        if 'guides' in meta or 'guides' not in new or (vol / 'model.glb').read_bytes() != (repo / 'model.glb').read_bytes():
            continue
        meta.update({k: new[k] for k in ('vein_segments', 'edges', 'guides')})
        if meta.get('arm_side', 'unknown') == 'unknown':
            meta['arm_side'] = new['arm_side']
        segment = {s['key']: s.get('segment') for s in new['sites']}
        for site in meta['sites']:
            site['segment'] = segment.get(site['key'])
        apply_names(meta)
        (vol / 'meta.json').write_text(dump_meta(meta), encoding='utf-8')
        audit('backfill', repo.name, who='system')


def audit(action: str, target: str, who: str = 'team', **extra) -> None:
    """Who/what/when only, never photo content or secrets."""
    line = {'at': dt.datetime.now(dt.UTC).isoformat(timespec='seconds'), 'who': who, 'action': action, 'target': target, **extra}
    with open(root() / 'audit.log', 'a', encoding='utf-8') as f:
        f.write(json.dumps(line) + '\n')
