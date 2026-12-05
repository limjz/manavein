# Capture-to-Catalog Flow Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One Railway-hosted FastAPI app that serves the catalog site plus a passcode-gated Lecturer mode with two ways to add an arm — camera (consent → guide → photo → taps → quality gate → cut-out → generate mock/hi3d → import) or Upload GLB — each with the overview filled in during creation and editable later.

**Architecture:** `backend/app/` (FastAPI) reuses `pipeline/manavein` (cutout, quality, importer) and serves `site/` as static files; arms live on a volume (`STORAGE_DIR`), seeded from `site/models/` on start. One in-process background thread runs generate jobs, one at a time. Frontend stays one hash-routed page; its JS moves to `site/app.js` for CSP.

**Tech Stack:** Python 3.12, FastAPI, uvicorn, python-multipart, httpx, Pillow + pillow-heif, existing numpy/opencv/scikit-image/trimesh; pytest + ruff; Docker on Railway.

**Spec:** `docs/superpowers/specs/2026-12-05-capture-flow-design.md` (rules: `CLAUDE.md`, product: `docs/PLAN.md`)

## Global Constraints

- **Never call the real hi3d API in development or tests.** Tests use `httpx.MockTransport`; `HI3D_PROVIDER=mock` by default.
- Secrets are read only through `backend/app/settings.py` from env: `TEAM_PASSCODE`, `HI3D_ACCESS_KEY`, `HI3D_SECRET_KEY`. They never appear in logs, responses, URLs or frontend code.
- **Every lecturer route** (`/api/captures*`, `/api/arms/upload`, `/api/generate`, `/api/jobs/*`, `PATCH /api/arms/*`, `/api/credits`) requires header `X-Team-Passcode` matching `TEAM_PASSCODE` (`hmac.compare_digest`). An empty `TEAM_PASSCODE` refuses every protected route.
- Uploads: JPEG/PNG/HEIC/WebP by magic bytes, ≤ 15 MB, ≤ 40 megapixels, decoded and re-encoded (no EXIF), stored under random hex names.
- Consent required before capture: volunteer code `^V-\d{3,}$`, consent version `v1.0`, `public_ok` true, `captured_by` (initials, 1–40 chars); stored only under `STORAGE_DIR/private/`.
- `STORAGE_DIR/private/` is never served by the static mount; cut-out previews go out only through `/api/captures/{id}/cutout.png`.
- Headers on every response: CSP `default-src 'self'; script-src 'self' https://cdn.jsdelivr.net; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; img-src 'self' blob: data:; connect-src 'self' blob: data:; worker-src blob:`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`.
- Client errors are generic (`{"error": "<plain sentence>"}`); details go to `logging`.
- Every page keeps "Training use only, not for patient care."
- Credits: counter in `STORAGE_DIR/credits.json`, starts 200, reserve = one run (`HI3D_CREDITS_PER_RUN`), real run needs `confirm == "GENERATE"`.
- Quality gate thresholds (starting values, log in DECISIONS): arm fraction ≥ 0.20, Laplacian variance ≥ 60 on the 900-px crop, clipped (≤5 or ≥250 grey) ≤ 0.08 of arm pixels, vein signal ≥ 25 (PLAN A.1), skin-mask border touches ≤ 2 sides.
- Needs-review rule: segments < 5 → status `review`, hidden from catalog grid.
- Mock-generated arms carry `"sample": true` and show "Sample (mock model)".

## Review Focus

1. A phone HEIC or a 12-MP JPEG straight from the camera must pass upload and cut-out (no crash, no timeout) — test in Task 3 with a 4000×3000 synthetic JPEG.
2. Wrong or missing passcode on edit/real-generate must be refused even when the request skips the page — refusal tests in Tasks 2, 5, 6.
3. A second generate while one runs must be refused, not queued silently — test in Task 5.
4. A tap outside the arm (cut-out finds nothing) must return a retake message, not a 500 — test in Task 3.
5. hi3d `failed` state / expired URL / timeout must end the job as `failed` with a plain reason and no credit deducted locally — test in Task 5.

---

### Task 1: Backend skeleton, storage, static serving, security headers, Docker

**Files:**
- Create: `backend/app/__init__.py`, `backend/app/settings.py`, `backend/app/storage.py`, `backend/app/main.py`, `backend/requirements.txt`, `backend/tests/conftest.py`, `backend/tests/test_static.py`, `Dockerfile`, `.dockerignore`, `ruff.toml`
- Modify: `.env.example` (add `TEAM_PASSCODE=`, `HI3D_ACCESS_KEY=`, `HI3D_SECRET_KEY=`, `HI3D_MODEL=`, `HI3D_RESOLUTION=`, `HI3D_CREDITS_PER_RUN=`), `pipeline/requirements.txt` (pin)

**Interfaces:**
- Produces: `settings.Settings` (frozen dataclass: `storage_dir: Path`, `team_passcode: str`, `provider: str`, `hi3d_access_key`, `hi3d_secret_key`, `hi3d_model`, `hi3d_resolution`, `hi3d_credits_per_run: int | None`), `settings.get() -> Settings` (reads env each call; tests use `monkeypatch.setenv`).
- Produces: `storage.models_dir() -> Path`, `storage.private_dir() -> Path`, `storage.seed_from_repo() -> None` (copy `site/models/<id>` into `models_dir()` when missing), `storage.audit(action: str, target: str, **extra) -> None` (append JSON line to `STORAGE_DIR/audit.log` with ISO time, who="team"|"anonymous").
- Produces: `main.app` (FastAPI). `GET /catalog.json` built by `manavein.importer.rebuild_catalog(site=<storage root>)` semantics but filtered (`status != "review"`); `GET /models/{id}/{file}` from `models_dir()` (allow only `meta.json|model.glb|veinmap.jpg|thumb.jpg`, id `^arm-\d+$`); static mount of `site/` at `/` last.
- Conftest fixture `client(tmp_path, monkeypatch)`: `STORAGE_DIR=tmp_path`, `TEAM_PASSCODE=test-pass`, `HI3D_PROVIDER=mock`, returns `TestClient(app)` after seeding.

- [ ] **Step 1: Write failing tests** in `backend/tests/test_static.py`:
  - `test_catalog_lists_seeded_arms`: `GET /catalog.json` → 200, ids == `["arm-01", "arm-04"]`.
  - `test_model_file_served`: `GET /models/arm-04/model.glb` → 200, body starts `b"glTF"`.
  - `test_private_and_traversal_refused`: `GET /models/arm-04/../../private/x`, `GET /models/arm-04/consent.json`, `GET /private/arm-04/consent.json` → all 404.
  - `test_security_headers`: `GET /` → has `content-security-policy` containing `script-src 'self' https://cdn.jsdelivr.net`, `x-content-type-options == "nosniff"`, `referrer-policy == "same-origin"`.
- [ ] **Step 2: Run** `pipeline/.venv/Scripts/python -m pytest backend/tests -q` → FAIL (no module).
- [ ] **Step 3: Implement** settings, storage, main (headers via one `@app.middleware("http")`; seed on startup via lifespan). Pin deps in `backend/requirements.txt` (`-r ../pipeline/requirements.txt` plus fastapi, uvicorn[standard], python-multipart, httpx, pillow, pillow-heif, pytest, ruff) with exact `==` versions from `pip freeze` after install. Dockerfile: `python:3.12-slim`, install `backend/requirements.txt`, copy repo, `CMD uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-8000}`, `PYTHONPATH=/app:/app/pipeline`.
- [ ] **Step 4: Run** tests → PASS; `ruff check backend pipeline/manavein` → clean.
- [ ] **Step 5: Commit** `feat(backend): skeleton, volume storage, static site, security headers`.

### Task 2: Team passcode (server-checked) + rate limit

**Files:**
- Create: `backend/app/auth.py`, `backend/tests/test_auth.py`
- Modify: `backend/app/main.py`

**Interfaces:**
- Produces: `auth.require_team(request) -> None` FastAPI dependency (raises 401 `{"error":"Team passcode required."}`), `auth.is_team(request) -> bool`, `auth.rate_limit(key: str, limit: int, per_s: int) -> dependency` (in-memory, per client IP; 429 `{"error":"Too many attempts. Wait a minute."}`).
- Produces route: `POST /api/auth/check` (dependency `require_team`, limit 5 failures/min/IP) → `{"ok": true}`.

- [ ] **Step 1: Tests** `test_check_ok` (header `test-pass` → 200), `test_check_wrong` (→ 401), `test_check_missing` (→ 401), `test_check_rate_limited` (6 wrong in a row → last is 429), `test_empty_passcode_env_refuses` (`TEAM_PASSCODE=""`, header `""` → 401).
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** with `hmac.compare_digest`; failures counted only on wrong passcode; audit `auth_fail`.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(backend): server-checked team passcode with rate limit`.

### Task 3: Importer updates + quality gate + capture upload/cut-out route

**Files:**
- Create: `pipeline/manavein/quality.py`, `pipeline/tests/test_quality.py`, `backend/app/captures.py`, `backend/tests/test_captures.py`
- Modify: `pipeline/manavein/importer.py`, `pipeline/manavein/cutout.py` (return mask + composed image instead of only writing; keep CLI behaviour), `pipeline/manavein/__main__.py`, `pipeline/tests/test_import.py`

**Interfaces:**
- Produces: `cutout.cutout_array(bgr: np.ndarray, elbow_xy, fist_xy, size=1024) -> tuple[np.ndarray, np.ndarray, float]` (square white-background cut-out BGR, arm mask in original photo coords, arm fraction); existing `cutout(path, seed_xy, out, size, fist_xy)` wraps it. Empty/degenerate mask → `ValueError("arm not found")`.
- Produces: `quality.check(bgr: np.ndarray, mask: np.ndarray) -> dict` → `{"passed": bool, "scores": {"arm_fraction", "sharpness", "clipped", "vein_signal", "border_sides"}, "reasons": [str]}` using the Global Constraints thresholds; vein signal exactly PLAN A.1 on the mask crop resized to long side 900. Reasons are the PLAN step 3 messages ("Move closer", "Hold still", "Too bright / too dark", "Use a plain cloth", "No visible veins. Tighten the tourniquet, make a fist, retake with light from above, or palpate.").
- Modify `importer.import_glb(..., sample: bool = False, consent_record: dict | None = None, log=logging.getLogger(__name__).info)`: blank defaults `title=""` (UI shows "Untitled arm-NN"), `desc=""`, `notes=""`; `status = "none" if segments == 0 else "review" if segments < 5 else "ready"`; meta gets `"sample": sample`; `consent_record` merged into private `consent.json` (adds `captured_by`); bake computes in `float32`.
- Produces: `captures.router` with `POST /api/captures` (multipart: `photo`, `volunteer_code`, `captured_by`, `public_ok`, `elbow_x`, `elbow_y`, `fist_x`, `fist_y`; team only; rate limit 10/min/IP) → `{"capture_id": hex, "passed": bool, "reasons": [...], "scores": {...}}`; writes `private/captures/<id>/photo.jpg`, `cutout.png`, `consent.json`, `quality.json`; `GET /api/captures/{id}/cutout.png` (id `^[0-9a-f]{32}$`). Gate fail still returns 200 with `passed:false` and deletes `photo.jpg`/`cutout.png` (nothing kept).
- Produces: `captures.load(capture_id) -> dict` (consent + quality + paths) for Task 5.

- [ ] **Step 1: Tests**
  - `pipeline/tests/test_quality.py`: `test_blurry_fails` (synthetic 1200×900 skin-coloured ellipse arm + GaussianBlur σ=8 → `"Hold still"` in reasons), `test_small_arm_fails` (arm covering 5 % → `"Move closer"`), `test_overexposed_fails` (arm pixels 255 → `"Too bright / too dark"`), `test_flat_arm_low_vein_signal` (no lines → `vein_signal < 25`), `test_dark_lines_raise_vein_signal` (same arm + 6 dark 9-px curved lines → higher `vein_signal` than flat).
  - `pipeline/tests/test_import.py`: keep demo assertions (segments 15, sites A–D, status `ready`, `sample` False, title `""`); add `test_review_rule` (monkeypatch `trace.trace` to return 3 segments → status `review`).
  - `backend/tests/test_captures.py`: `test_capture_requires_passcode` (no header → 401), `test_no_consent_refused` (missing `volunteer_code` → 422; `public_ok=false` → 400), `test_name_not_code_refused` (`volunteer_code="John"` → 422), `test_not_an_image_refused` (`photo=b"%PDF-1.4"` → 400), `test_too_big_refused` (15 MB + 1 → 413), `test_large_jpeg_ok` (4000×3000 synthetic arm JPEG with EXIF → 200, stored `photo.jpg` has no EXIF, `capture_id` 32 hex), `test_tap_off_arm` (taps on background → 200 `passed:false`, reasons contain `"Arm not found"`), `test_cutout_preview_route` (passing synthetic → `GET .../cutout.png` 200 `image/png`; bad id → 404).
- [ ] **Step 2: Run** both test folders → FAIL.
- [ ] **Step 3: Implement.** Magic bytes: JPEG `FF D8 FF`, PNG `89 50 4E 47`, WebP `RIFF....WEBP`, HEIC `ftypheic|ftypheix|ftypmif1` at offset 4. Decode with Pillow (`pillow_heif.register_heif_opener()`), `ImageOps.exif_transpose`, reject > 40 MP, convert RGB → BGR array, save JPEG q95 without EXIF.
- [ ] **Step 4: Run** → PASS (`pipeline/tests`, `backend/tests`), ruff clean.
- [ ] **Step 5: Commit** `feat: quality gate, capture upload + cut-out route, importer review rule`.

### Task 4: hi3d client + mock provider (no network in tests) + docs/API.md

**Files:**
- Create: `backend/app/providers.py`, `backend/tests/test_providers.py`, `docs/API.md`

**Interfaces:**
- Produces: `providers.MockProvider().generate(image: Path, dest: Path, on_status: Callable[[str], None]) -> Path` (sleep 3 s, copy `samples/demo_arm.glb`).
- Produces: `providers.Hi3dProvider(settings, client: httpx.Client | None = None, poll_s=5, timeout_s=600).generate(image, dest, on_status) -> Path`:
  `POST https://api.hitem3d.ai/open-api/v1/auth/token` (Basic base64(access:secret)) → `data.accessToken`; `POST /open-api/v1/submit-task` multipart `images`, `request_type=3`, `model`, `resolution`, `format=2`; poll `GET /open-api/v1/query-task?task_id=` until `data.state` in `success|failed`; download `data.url`. Business `code != 200` or `failed` → `ProviderError(<plain reason>)`. Never logs the key or token.
- Produces: `providers.get(settings, real: bool) -> MockProvider | Hi3dProvider` (real only when `settings.provider == "hi3d"`; missing model/resolution/credits-per-run → `ProviderError("hi3d is not configured")`).

- [ ] **Step 1: Tests** with `httpx.MockTransport`: `test_hi3d_happy_path` (token → submit → queueing → success → download bytes `b"glTF..."`; asserts multipart fields `request_type=3`, `format=2`, model/resolution from settings; Bearer header), `test_hi3d_failed_state` (→ `ProviderError`), `test_hi3d_business_error` (`code` 30010000 → `ProviderError` mentioning balance), `test_hi3d_timeout` (`timeout_s=0.01` → `ProviderError`), `test_key_not_logged` (caplog contains neither key nor token), `test_mock_returns_demo_glb`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement**; write `docs/API.md` from the findings in the spec (endpoints, fields, states, credit table, 1-hour URL expiry, open items: token lifetime, retention, alpha handling).
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(backend): hi3d client and mock provider`.

### Task 5: Generate jobs + credit guard

**Files:**
- Create: `backend/app/jobs.py`, `backend/tests/test_jobs.py`
- Modify: `backend/app/main.py`

**Interfaces:**
- Consumes: `captures.load`, `providers.get`, `importer.import_glb(..., site=<storage root>, private=private_dir(), sample=not real, consent_record=...)`.
- Produces routes: `POST /api/generate` JSON `{"capture_id": str, "real": bool, "confirm": str, "overview": Overview}` (team only; `Overview` from Task 6, applied to the new meta) (rate limit 3/min/IP) → `{"job_id": hex}`; `GET /api/jobs/{job_id}` → `{"state": "running|done|failed", "step": str, "arm_id": str|null, "error": str|null}`; `GET /api/credits` (team only) → `{"remaining": int, "per_run": int|null, "provider": str}`.
- Rules: capture must have `passed: true` (else 400 "Photo did not pass the quality check."); whole route requires team passcode (401), `confirm == "GENERATE"` (400), configured hi3d (503 "Real 3D generation is not set up."), `remaining - per_run >= per_run` (402 "Not enough credits left."); one job at a time (409 "A model is already being generated."). Credits deducted only after provider success. Audit `generate` with `real`, credits.

- [ ] **Step 1: Tests**: `test_mock_generate_end_to_end` (passing capture → job → poll until `done` within 60 s → arm in `/catalog.json`? only if `ready`; meta `sample` true, title `""`), `test_failed_gate_refused`, `test_generate_requires_passcode`, `test_real_requires_confirm`, `test_real_not_configured`, `test_real_low_credits` (credits.json remaining 40, per_run 25 → 402), `test_one_job_at_a_time` (patch MockProvider sleep long → second POST 409), `test_provider_failure_no_charge` (patched provider raises → job `failed` with reason, credits unchanged).
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** with `threading.Thread(daemon=True)` and a module-level lock + dict of jobs.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(backend): generate jobs with credit guard`.

### Task 6: Edit overview route + Upload GLB route

**Upload GLB (added 2026-12-06):**
- Produces: `glbcheck.validate(data: bytes) -> None` in `backend/app/glbcheck.py`: ≤ 50 MB, magic `glTF` version 2, JSON chunk ≤ 2 MB and parses, no external `uri` (only `data:` URIs or buffer views), at least one material with `pbrMetallicRoughness.baseColorTexture`; raises `ValueError(<plain reason>)`. Vertex cap 3,000,000 and texture ≤ 8192 checked after `trimesh.load` in the job.
- Produces: `POST /api/arms/upload` (team only, rate limit 3/min/IP) multipart `glb`, `overview` (JSON string of `Overview`), `volunteer_code`, `captured_by`, `public_ok`, `from_front_photo` (bool → coverage front `photo` else `generated`) → `{"job_id": hex}`; job uses Task 5's runner and one-at-a-time lock (no provider, no credits), saves the GLB under a random name in `private/uploads/`, runs `import_glb(sample=False)`, applies the overview. Audit `upload`.
- Tests: `test_upload_requires_passcode` (401), `test_upload_not_glb` (`b"PK.."` → 400), `test_upload_external_uri` (crafted GLB with `"uri": "http://x/y.bin"` → 400), `test_upload_no_texture` (→ 400), `test_upload_demo_glb` (`samples/demo_arm.glb` → job `done`, new arm has the overview title and 15 segments).


**Files:**
- Create: `backend/app/arms.py`, `backend/tests/test_arms.py`
- Modify: `backend/app/main.py`

**Interfaces:**
- Produces: `PATCH /api/arms/{arm_id}` (team only) JSON pydantic `Overview` with optional `title` (≤ 120), `desc` (≤ 1000), `notes` (≤ 2000), `arm_side` in `left|right|unknown`, `difficulty` in `easy|medium|hard|unrated`, `palpation_checked: bool` → updated meta; rewrites meta via `importer.dump_meta`, rebuilds catalog; audit `edit`.

- [ ] **Step 1: Tests**: `test_edit_requires_passcode` (401), `test_edit_unknown_arm` (404), `test_edit_bad_value` (`difficulty="super"` → 422), `test_edit_saves` (title + notes persist in `GET /models/<id>/meta.json` and `/catalog.json`), `test_edit_bad_id` (`../x` → 404).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(backend): edit arm overview`.

### Task 7: Lecturer UI (frontend)

**Files:**
- Create: `site/app.js` (all page JS, ES module, one `app` namespace)
- Modify: `site/index.html` (remove inline `<script>` body, add `<script type="module" src="app.js">`, add `#capture` section and Edit-overview form, passcode dialog)

**Interfaces:**
- Consumes: Task 2–6 routes. Passcode kept in `sessionStorage['manavein-pass']`, sent as `X-Team-Passcode`.
- Behaviour:
  - **Lecturer button** opens an in-page `<dialog>` asking for the passcode → `POST /api/auth/check` → 200 switches to Lecturer; 401/429 shows the server message; Student button clears it. Without a backend (workers.dev static backup) the button shows "Lecturer mode needs the live demo server."
  - **Nav:** Lecturer sees "Capture new arm" (`#capture`) and "Upload GLB" (`#upload`, real: file + overview + consent → `POST /api/arms/upload` → job progress → opens the new arm).
  - **Capture wizard** (one section, steps shown one at a time, Back buttons): (1) consent text from the spec + volunteer code + captured-by initials + public-page tick; (2) PLAN step 2 checklist, all ticked to continue; (3) "Take photo" `<input type=file accept="image/*" capture="environment">` and "Choose file"; preview; (4) tap elbow then fist on the photo (markers drawn, "Reset taps"), Submit → `POST /api/captures`, spinner; fail → reasons list + "Retake"; pass → cut-out preview + scores; (5) Overview form (title, description, side, difficulty, notes) filled before generating; (6) Generate: shows "Free demo model (mock)" by default; team sees "Real hi3d.ai run" option with credits from `/api/credits`, cost, and a text box that must equal `GENERATE`; then progress from `/api/jobs/{id}` every 2 s; done → `#<arm_id>` in Lecturer view.
  - **Arm page (simplified):** viewer + Front / Show vein map / Show sites A–D / Place pin / Clear pin; one Overview card; one honesty line "Front from photo, other sides AI-generated · Not yet checked by palpation · N veins traced" (from `coverage.front`, `palpation_checked`, `segments`); Capture conditions, Vein findings, Teaching-notes, Consent and "Could have" panels removed. "Untitled arm-NN" when title is blank; Lecturer sees "Edit overview" form (title, description, side, difficulty, notes, palpation tick) → `PATCH`; errors shown inline. `sample: true` → "Sample (mock model)" pill; status `review` → "Needs review: model may be rotated" pill.
  - All user text via `textContent`; every `fetch` wrapped, failures shown in the page.

- [ ] **Step 1:** Run backend locally (`STORAGE_DIR=storage TEAM_PASSCODE=dev-pass uvicorn backend.app.main:app --port 8000` with `PYTHONPATH=.;pipeline`).
- [ ] **Step 2:** Implement; check in Chrome at desktop width: no CSP errors in console; wrong passcode refused; full mock flow with a synthetic arm photo reaches the new arm; edit overview saves and survives reload; student view hides Capture and Edit.
- [ ] **Step 3:** Commit `feat(site): lecturer mode, capture wizard, edit overview`.

### Task 8: Ship to Railway

**Files:**
- Modify: `README.md` (local run, test, deploy commands; Railway variables), `docs/DECISIONS.md` (gate thresholds, Railway, passcode), `Pending/login.md` (passcode now real server check; accounts still pending)

- [ ] **Step 1:** `pipeline/.venv/Scripts/python -m pytest pipeline/tests backend/tests -q` → all pass; `ruff check .` clean; `pip-audit -r backend/requirements.txt` → record result.
- [ ] **Step 2:** `docker build -t manavein .` if Docker is available; otherwise note it and rely on Railway's build log.
- [ ] **Step 3:** Commit, push `feature/capture-flow`, open PR into `main`; owner merges and connects Railway (volume `/data`, variables, domain).
- [ ] **Step 4:** On the Railway URL: catalog loads, Lecturer passcode works, one full **mock** capture with a real arm photo, edit overview, reload persists. Real hi3d run only after the owner's typed approval in chat.
