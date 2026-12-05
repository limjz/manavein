# Capture-to-catalog flow on Railway — design

Date: 2026-12-05. Deadline: hackathon submission Sun 6 Dec 2026, 12:00. Hackathon only; no growth after.

## Intent
Judges get one public live-demo URL where the whole system works: consent → photo guide → camera/upload →
arm cut-out → 3D model (hi3d.ai) → auto vein trace → new arm in the catalog with an empty overview the user fills in.
Users: our team on stage; judges clicking the link afterwards.

## Scope update (owner, 2026-12-06): keep it very simple
- Catalog shows the uploaded 3D arms. Two ways in, both on the Lecturer page: **camera photo** (cut-out → hi3d → import) or
  **Upload GLB** (server checks the file, traces, picks sites, imports).
- The lecturer fills the **overview** (title, description, side, difficulty, notes) while creating the arm, and can edit it later.
- Arm page: 3D model, **Show vein map**, **Show sites A–D**, pin practice (kept), one editable Overview card and one honesty
  line ("Front from photo, other sides AI-generated · Not yet checked by palpation · N veins traced"). Other panels removed.
- **Every lecturer route requires the team passcode** (capture, upload, generate, edit). Students only browse and practise.
- Quiz / flashcards: later, after the Railway deploy.

## Goals / non-goals / anti-goals
- Goals: one URL, full flow works for judges at zero cost (mock 3D), real hi3d run only by the team.
- Non-goals: accounts/roles, database, multi-view, PCA normalize, tutorial, admin page, delete endpoint.
- Anti-goals: anyone with the link spending hi3d credits; API key reaching the browser; uploaded arms vanishing on restart;
  consent details in public files.

## Approaches considered
| Approach | Trade-off | Decision |
|---|---|---|
| **One FastAPI app on Railway serving site + API** | One platform, one deploy, enough RAM (import peaks ~1.4 GB, measured), volume keeps new arms. ~$5/mo after trial | **Picked** by owner |
| Vercel (site) + Render free (API) | Two platforms + cross-origin calls; Render free 512 MB < 1.4 GB (import crashes), files wiped on restart, sleeps | Rejected |
| Laptop + tunnel | Link dies when laptop is off; judges visit later | Rejected (needs public URL) |

## Design
- **App:** `backend/app/main.py` (FastAPI, per CLAUDE.md repo map; `site/` keeps its name). Serves `site/` as static files and `/api/*`. Dockerfile at repo root; Railway builds it.
- **Storage:** Railway volume at `STORAGE_DIR=/data`. On start, repo arms (`site/models/*`) are copied into `/data/models` if missing.
  `/data/models` is the single source of truth; `/catalog.json` and `/models/*` are served from it. Consent and photos go to
  `/data/private/<id>/` (never served).
- **Pipeline reuse:** `manavein.cutout.cutout()` and `manavein.importer.import_glb()` unchanged in algorithm. Import memory cut
  (bake in float32) for headroom.
- **Capture page** (`#capture` in `site/index.html`, same style):
  1. Consent: plain text (what is captured, upload to hi3d.ai in China, retention 30 days for photos, deletion on request),
     volunteer code `V-###` (no names), "agrees to public demo page" tick. No consent → no camera.
  2. Photo guide checklist (plan step 2), every item ticked before the camera opens.
  3. Photo: `<input type=file accept="image/*" capture="environment">` (phone camera, full resolution) or file pick.
     JPEG/PNG/WebP, ≤ 15 MB; server re-encodes (drops EXIF).
  4. Two taps on the photo: elbow, then fist → `POST /api/cutout` → **quality gate** on the photo (arm found and ≥ 20 % of
     frame, sharpness = variance of Laplacian, exposure = clipped area, background not skin/wood-coloured, vein signal ≥ 25 per
     PLAN A.1) → fail: retake advice, nothing kept or uploaded → pass: cut-out preview. Retake or continue.
  5. Generate → `POST /api/generate` → job id; page polls `GET /api/jobs/<id>`; on done opens the new arm.
- **3D providers:** `mock` (default; returns `samples/demo_arm.glb` after ~3 s, free) and `hi3d`
  (`POST https://api.hitem3d.ai/open-api/v1/auth/token` Basic access:secret → Bearer; `POST /open-api/v1/submit-task` multipart
  `images`, `request_type=3`, `model`/`resolution` from env, `format=2`; poll `GET /open-api/v1/query-task?task_id=` every 5 s,
  timeout 10 min; download `data.url`).
- **Who can spend credits:** real hi3d only when the request carries `TEAM_PASSCODE` **and** `HI3D_PROVIDER=hi3d`; otherwise mock.
  Credit guard: local counter in `/data/credits.json` (start 200), cost per run from env (`HI3D_CREDITS_PER_RUN`), page shows
  cost and requires typing `GENERATE`, refuses below one run of reserve. Max 1 job at a time.
- **Needs-review rule:** a trace with < 5 segments sets status `review` ("needs review, model may be rotated") and the arm is
  hidden from the catalog grid (still reachable by the team via its link).
- **Mock arms are labelled "Sample (mock model)"** so a judge's test upload never looks like a real scan.
- **New arm:** `import_glb` with blank title/desc/notes, side `unknown`, difficulty `unrated`. Arm page shows an
  "Edit overview" form (title, description, side, difficulty, teaching notes) → `PATCH /api/arms/<id>` → rewrites meta.json +
  catalog. **Requires the team passcode** (owner chose passcode only, no accounts; full login stays in `Pending/login.md`).
- **Secrets:** `HI3D_ACCESS_KEY`, `HI3D_SECRET_KEY`, `TEAM_PASSCODE` only as Railway variables / local `.env`.
- **Cloudflare workers.dev site:** stays as a read-only backup link.

- **Security (CLAUDE.md, cheap parts):** passcode checked server side on every write/spend route (constant-time compare) with
  refusal tests; CSP `self` + cdn.jsdelivr.net (inline JS moved to `site/app.js`), nosniff, Referrer-Policy same-origin;
  uploads: magic bytes, JPEG/PNG/HEIC (`pillow-heif`), ≤ 15 MB, pixel cap, decode + re-encode, random file names; rate limits
  on cutout/generate; audit log (JSON lines on the volume, no photo content); consent record adds `captured_by`;
  generic client errors, details in logs; `logging`, not `print`.
- **Tooling:** pinned `requirements.txt`, ruff, pytest, one `pip-audit` run; no Makefile (Windows), README lists commands.
- **hi3d findings** recorded in `docs/API.md`.

## Builder's calls (owner can override)
- Gate thresholds are starting values (vein signal 25 from PLAN Q4; others set on the sample photos) and logged.
- hi3d model/resolution chosen after one owner-approved test run; default env `hi3dv3.0` / `2048quality` is **not** assumed.
- No delete endpoint (delete = remove folder on the volume by hand).
