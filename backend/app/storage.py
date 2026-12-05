"""Volume layout: <STORAGE_DIR>/models/<arm-id>/ (served), <STORAGE_DIR>/private/ (never served), audit.log, credits.json."""

import datetime as dt
import json
import shutil
from pathlib import Path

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


def audit(action: str, target: str, who: str = 'team', **extra) -> None:
    """Who/what/when only, never photo content or secrets."""
    line = {'at': dt.datetime.now(dt.UTC).isoformat(timespec='seconds'), 'who': who, 'action': action, 'target': target, **extra}
    with open(root() / 'audit.log', 'a', encoding='utf-8') as f:
        f.write(json.dumps(line) + '\n')
