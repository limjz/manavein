# Snapshot 1: project context

Taken 2026-12-06, from `main` at `cffea8d` (merge of PR #13). Built by reading the repo. Tests, the app and the live URL
were **not** run or checked.

Working rules: `CLAUDE.md`. Product plan: `docs/PLAN.md`. Live state: `docs/NOW.md`. Choices made: `docs/DECISIONS.md`.

## 1. What it is

ManaVein is a phlebotomy **training** web app, not a medical device. A volunteer's arm photo is cut out, turned into a 3D
model (hi3d.ai), raised veins are traced from the model's shape, a vein map is painted on, and practice sites A–D are
picked. Students rotate the arm and place a needle pin. Lecturers add, edit and delete arms.

Deadline: hackathon submission **Sun 6 Dec 2026, 12:00** (live demo URL).

## 2. Where it runs

| | |
|---|---|
| Repo | `github.com/limjz/manavein`, default branch `main` |
| Live | https://manavein-production.up.railway.app (Dockerfile, volume `/data`, `HI3D_PROVIDER=mock`) |
| Backup | `manavein.limjz.workers.dev`, old static copy of `site/`, builds disconnected |
| CI | `.github/workflows/tests.yml`: ruff check + pytest, on PRs to `main` and manual runs |

This clone has no virtualenv, `storage/` or `private/` yet.

## 3. Layout

| Path | Contents |
|---|---|
| `backend/app/main.py` | FastAPI app: security headers, error handlers, `/catalog.json`, `/models/<id>/<file>`, serves `site/` |
| `backend/app/auth.py` | Team passcode (`X-Team-Passcode` header), lockout, rate limits, in memory |
| `backend/app/captures.py` | Photo upload, decode and re-encode, cut-out, quality gate, consent record |
| `backend/app/jobs.py` | One background job at a time (thread), generate, job status, credit counter |
| `backend/app/arms.py` | Edit overview, delete arm, upload GLB |
| `backend/app/glbcheck.py` | GLB checks: size, header, JSON chunk, no external URIs, base-colour texture |
| `backend/app/providers.py` | `MockProvider` (copies `samples/demo_arm.glb`) and `Hi3dProvider` |
| `backend/app/settings.py`, `storage.py`, `schemas.py` | Env config, volume layout and audit log, Pydantic models |
| `pipeline/manavein/` | `cutout.py`, `trace.py` (render, trace, bake, sites), `quality.py`, `importer.py`, `__main__.py` (CLI) |
| `site/` | `index.html`, `app.js` (about 685 lines, no build step), `catalog.json`, `models/arm-01`, `models/arm-04` |
| `reference/` | Proven prototype. Port from it, do not edit |
| `docs/superpowers/` | Capture-flow design spec and plan (5 Dec) |
| `Pending/login.md` | Open item: per-person accounts |

## 4. Flow

1. Lecturer enters the team passcode.
2. Capture: consent (volunteer code `V-###`, initials) → guide checklist → photo (phone camera, webcam or file) → tap elbow, then fist.
3. `POST /api/captures`: cut-out and quality gate. A rejected photo is deleted.
4. `POST /api/generate`: mock or real hi3d, then `import_glb` (render, trace, bake, sites, `meta.json`).
5. The page polls `GET /api/jobs/<id>` and opens the new arm.
6. Alternative: `POST /api/arms/upload` with a ready GLB.

Frontend routes: `#catalog`, `#arm-NN`, `#capture`, `#upload` (the last two are lecturer only).

## 5. API

| Route | Passcode | Rate limit per IP per minute |
|---|---|---|
| `GET /catalog.json`, `GET /models/<id>/<file>` | no | none |
| `POST /api/auth/check` | yes | lockout only |
| `POST /api/captures` | yes | 10 |
| `GET /api/captures/<id>/cutout.png` | yes | none |
| `POST /api/generate` | yes | 3 |
| `GET /api/jobs/<id>`, `GET /api/credits` | yes | none |
| `POST /api/arms/upload` | yes | 3 |
| `PATCH /api/arms/<id>`, `DELETE /api/arms/<id>` | yes | none |

Five wrong passcodes in a minute from one IP lock it out.

## 6. Numbers that matter

- Quality gate: arm ≥ 20 % of photo, sharpness ≥ 15, clipped ≤ 8 %, vein signal ≥ 25, skin colour on ≤ 2 borders. Needs calibration.
- Arm status: 0 segments `none`, 1–4 `review` (left out of the catalog), 5 or more `ready`.
- Reference result for `samples/demo_arm.glb`: 15 segments, sites A–D (asserted in `pipeline/tests/test_import.py`).
- Current repo arms: Arm 01 (11 segments), Arm 04 (15 segments).
- Limits: photo ≤ 15 MB and ≤ 40 MP, GLB ≤ 50 MB, ≤ 3,000,000 vertices, texture ≤ 8192 px, ≥ 20,000 faces.
- Credits: start 200, one run kept in reserve, deducted only after success. About 25 per run on v2.1 1536fast (`docs/API.md`).
- Import peak memory about 1.4 GB (from the design spec).

## 7. Run and test (Linux)

```bash
python -m venv pipeline/.venv
pipeline/.venv/bin/python -m pip install -r backend/requirements.txt
STORAGE_DIR=storage TEAM_PASSCODE=dev-pass HI3D_PROVIDER=mock PYTHONPATH=.:pipeline \
  pipeline/.venv/bin/python -m uvicorn backend.app.main:app --port 8000
pipeline/.venv/bin/python -m pytest -q
pipeline/.venv/bin/python -m ruff check .
```

There is no Makefile (owner's choice); the README commands are written for Windows Git Bash.

## 8. Owner overrides of `CLAUDE.md` (from `docs/DECISIONS.md`)

- Hosting on Railway, not laptop + tunnel.
- Team passcode instead of accounts, roles, sessions, CSRF or a database.
- Model normalisation reduced to the "< 5 segments needs review" rule.
- `site/` instead of `web/`.
- The "Training use only, not for patient care" top banner was removed for the demo.

## 9. State

Done: lecturer mode, capture wizard, GLB upload, edit overview, delete arm, catalog view switcher (medium, small, list),
arm page redesign.

In progress: nothing, per `docs/NOW.md`.

Next:
- Real hi3d run: set `HI3D_*` in Railway, then the owner's typed approval in chat.
- Quiz or flashcards (discuss first). Student page polish.

## 10. Gaps

Recorded in the docs:
- 30-day deletion of original photos is not built.
- Jobs live in memory; a restart loses a running job.
- No per-person accounts; one shared passcode.
- Vein map accuracy against palpation is untested (PLAN section 2).

Noticed while taking this snapshot (from reading the code, not tested):
- Rate limits and lockout key on the first `X-Forwarded-For` value. If Railway's proxy passes a client-supplied header
  through, the lockout can be bypassed. Check this first.
- Model files are public to anyone who knows the URL, including `review` arms that are only left out of the catalog.
- A capture that passes the gate but is never generated stays in `private/captures/`.
- `MAX_COST_PER_DAY_USD` is required by `CLAUDE.md` but `settings.py` does not read it.
- `.env.example` still lists `HI3D_API_KEY`, `FAL_KEY`, `APP_SECRET` and `MAX_COST_PER_DAY_USD`, which `settings.py` does not read.
- The CSP also allows Google Fonts and inline styles, wider than `CLAUDE.md` states.
- CI does not run `pip-audit`.
- `docs/PRIVACY.md` and `docs/VALIDATION.md` do not exist.
- `Pending/login.md` and parts of `docs/PLAN.md` still describe the static Cloudflare setup.

## 11. Rules not to break

- No paid hi3d call without the owner's typed approval. Use the mock provider for development and tests.
- No secrets, photos or names in the repo. Volunteer codes only.
- Never push to `main`; one feature branch and PR. Stack UI changes on one open PR until it is merged.
- Failures get a clear status and reason; never save a guessed result as real.
