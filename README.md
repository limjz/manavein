# ManaVein

3D phlebotomy practice catalog. **Training use only — not a medical device.**

A volunteer's arm photo (tourniquet, fist, light from above) becomes a 3D model (hi3d.ai). The pipeline traces raised veins on
the model's surface, bakes a vein map, and picks practice sites A–D. Students browse the catalog, rotate the arm and practise
pin placement. Lecturers (team passcode) add arms from a camera photo or an uploaded GLB and fill in the overview.

- Rules: `CLAUDE.md` · Plan: `docs/PLAN.md` · Decisions: `docs/DECISIONS.md` · hi3d API notes: `docs/API.md`
- Original photos and consent records live in `private/` / the storage volume, never in the repo or on the public site.

## Run locally (Windows, Git Bash)
```bash
python -m venv pipeline/.venv
pipeline/.venv/Scripts/python -m pip install -r backend/requirements.txt
STORAGE_DIR=storage TEAM_PASSCODE=dev-pass HI3D_PROVIDER=mock PYTHONPATH=".;pipeline" \
  pipeline/.venv/Scripts/python -m uvicorn backend.app.main:app --port 8000
# open http://localhost:8000 ; Lecturer passcode: dev-pass
```
(macOS/Linux: `PYTHONPATH=.:pipeline`. Or put the variables in `.env` and add `--env-file .env`.)

## Test and lint
```bash
pipeline/.venv/Scripts/python -m pytest -q          # backend + pipeline (~70 s)
pipeline/.venv/Scripts/python -m ruff check .
pipeline/.venv/Scripts/python -m pip_audit -r backend/requirements.txt
```

## Pipeline CLI (laptop)
```bash
cd pipeline
python -m manavein cutout <photo> --elbow 0.5,0.2 --fist 0.5,0.85
python -m manavein import <model.glb> --id arm-07 --title "..." --consent V-007
python -m manavein rebuild-catalog
```

## Deploy (Railway)
Dockerfile at the repo root. Service settings: volume mounted at `/data`; variables:
`STORAGE_DIR=/data`, `TEAM_PASSCODE`, `HI3D_PROVIDER=mock|hi3d`, `HI3D_ACCESS_KEY`, `HI3D_SECRET_KEY`, `HI3D_MODEL`,
`HI3D_RESOLUTION`, `HI3D_CREDITS_PER_RUN`. Real hi3d runs only when `HI3D_PROVIDER=hi3d` and all hi3d variables are set.
The Cloudflare `workers.dev` site (`wrangler.jsonc`) is a read-only backup of `site/`.
