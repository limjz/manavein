"""The one place secrets and config are read (CLAUDE.md). Read on every call so tests can monkeypatch env."""

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    storage_dir: Path
    team_passcode: str
    provider: str
    hi3d_access_key: str
    hi3d_secret_key: str
    hi3d_model: str
    hi3d_resolution: str
    hi3d_credits_per_run: int | None


def get() -> Settings:
    e = os.environ.get
    per_run = e('HI3D_CREDITS_PER_RUN', '').strip()
    return Settings(
        storage_dir=Path(e('STORAGE_DIR', 'storage')).resolve(),
        team_passcode=e('TEAM_PASSCODE', ''),
        provider=e('HI3D_PROVIDER', 'mock').strip().lower(),
        hi3d_access_key=e('HI3D_ACCESS_KEY', ''),
        hi3d_secret_key=e('HI3D_SECRET_KEY', ''),
        hi3d_model=e('HI3D_MODEL', '').strip(),
        hi3d_resolution=e('HI3D_RESOLUTION', '').strip(),
        hi3d_credits_per_run=int(per_run) if per_run else None,
    )
