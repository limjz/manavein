# Decisions

One line per decision not settled by PLAN.md.

- 2026-12-05: Bootstrap commit pushed to `main` (README, .gitignore, .env.example) so feature branches have a PR base. Approved by owner.
- 2026-12-05: Normalize step (5) skipped for the hackathon; importer assumes hi3d GLBs come upright with the scanned side facing +z, like Arm 01/04.
- 2026-12-05: Deploy via Cloudflare Pages connected to GitHub (auto-deploy on merge to `main`).
- 2026-12-05: `.claude/settings.local.json`, `.venv/`, `storage/` added to .gitignore.
- 2026-12-05: Site is plain static HTML/JS (no Vite/TS build) for the hackathon; owner approved. Move to Vite later if the site grows.
- 2026-12-05: Prototype sample entries Arm 02 / Arm 03 (thumbnails only, no GLB) dropped from the catalog; owner approved.
- 2026-12-05: Pipeline modules collapsed to `trace.py` (render + trace + bake + sites), `cutout.py`, `importer.py`, `__main__.py` (CLI). quality/normalize come later.
- 2026-12-05: `catalog.json` holds summaries only; the arm page fetches `models/<id>/meta.json`. Debug images (trace, sites) go to `private/<id>/`, never to `site/`.
- 2026-12-05: Imported arms get status "ready" when at least one vein is traced, "none" otherwise; the lecturer edits `meta.json` to change it.
- 2026-12-05: Site stays one hash-routed `site/index.html` (#catalog, #arm-<id>, #upload) like the prototype, instead of separate index/arm/capture pages.
- 2026-12-05: "Upload GLB" and "Delete" on the static site act on this browser visit only (no backend); real import/deletion is done with the laptop pipeline. The page says so.
- 2026-12-05: Arm 04 volunteer (a teammate) consented to having the arm model on a public web page (confirmed by owner in chat). Get the same explicit "public page" consent for every new volunteer.
- 2026-12-05: Consent details (volunteer code, consent date/version, photo deletion date) moved out of public `meta.json` into `private/<arm-id>/consent.json` (gitignored). Older commits of `meta.json` on feature branches still contain the volunteer codes V-001/V-004 (pseudonyms, private repo).
- 2026-12-05: Login/access control is open, tracked in `Pending/login.md` (recommended: Cloudflare Access in front of the site).
- 2026-12-05: Deploy via Cloudflare Workers static assets (`wrangler.jsonc`, assets dir `site/`) instead of Pages; the owner's Cloudflare UI only offers Workers.
- 2026-12-05: Owner's CLAUDE.md adopted as the working rules (copied to repo root). Overrides chosen by owner for the hackathon: hosting = Railway (not laptop + tunnel); auth = team passcode only (no accounts/DB); normalize = only the "< 5 segments -> needs review" rule; keep `site/` (backend goes in `backend/`), no Makefile. Quality gate included.
- 2026-12-06: Live demo backend = FastAPI in `backend/app`, one Docker service on Railway with a volume at `/data` (arms, private captures/uploads, audit.log, credits.json). Repo arms are copied onto the volume at start.
- 2026-12-06: Quality gate starting thresholds: arm ≥ 20 % of photo, sharpness (Laplacian variance at 900 px) ≥ 15, clipped ≤ 8 %, vein signal ≥ 25, skin colour on ≤ 2 photo borders. Calibrate on the first real photos.
- 2026-12-06: Every lecturer route (capture, generate, jobs, credits, upload, edit) requires the team passcode server side; 5 wrong tries per minute per IP locks out for a minute. The Lecturer button asks for the passcode and checks it with the server.
- 2026-12-06: Real hi3d runs need `HI3D_PROVIDER=hi3d` + all hi3d variables + typing GENERATE; credits counted in `/data/credits.json` (start 200, one run kept in reserve, deducted only after success).
- 2026-12-06: Arms made with the mock provider are marked `sample: true` ("Sample (mock model)"); arms with < 5 traced segments get status `review` and are hidden from the catalog grid.
- 2026-12-06: Owner asked to remove the top 'Training use only, not for patient care' banner (overrides the CLAUDE.md every-page rule for the demo).
- 2026-12-06: Deleting an arm removes its model folder, private consent folder and source photo/GLB (tracked as `source` in consent.json); audit keeps only the arm id. Repo sample arms are seeded once (`/data/.seeded` marker), so a deleted sample stays deleted.
- 2026-12-06: Traced segments are named from position only (`importer.name_segment`): off the centre line (> 0.25) = cephalic on the thumb side, basilic on the other; median cubital needs elbow band < 0.35, |off| ≤ 0.5 and a slant of > 20° with the lower end on the thumb side; central traces from band 0.35 = median antebrachial; nothing below band 0.8 is named (wrist traces are likely tendons). Pieces are grouped under one name, never joined with invented lines. Owner chose strict rules over hand labels: Arm 04 shows no median cubital and sites A and B are basilic.
- 2026-12-06: Thumb side = viewer's right for a left arm (inner arm facing +z, elbow up); checked against the fist on Arm 04. Arm 01 and Arm 04 are left arms (owner).
- 2026-12-06: Left/Right is required on Capture and Upload GLB (server side too). Live volume arms are not migrated: only new imports get vein names.
- 2026-12-06: Pin feedback no longer shows millimetres (model scale is not calibrated), only On the vein / Close / Missed. Replaces the CLAUDE.md "label the distance as an estimate" rule.
- 2026-12-06: Capture has a 60 s tourniquet countdown, then a 2 min wait before it can restart.
- 2026-12-06: Case quiz: cases are data in `site/cases.json` (owner's answers; wrong options written by Claude, awaiting medical review). Highlights are SVG over model-viewer following per-segment 3D paths, because the arm is one textured mesh. Nerve, brachial artery, missing median cubital, IV site, swelling and affected skin are drawn as captioned illustrations, not scan results; elbow illustrations are anchored on site A.
- 2026-12-06: At startup, repo arms already on the volume get the new vein data if their model.glb is byte-identical (owner approved; replaces "live arms are not migrated"). Lecturer edits are kept.
- 2026-12-06: Viewer zoom: mouse wheel scrolls the page; zoom with Ctrl+wheel, pinch or the +/− buttons (team review P3).
- 2026-12-06: AI-generated sides: the model turns grey with a "No scan data" badge when the camera is more than 75° from the front (photo) view; per-texel greying would need coverage data we don't have.
- 2026-12-06: Lesson 1 opens the first catalog arm with a traced median cubital vein. No "Hard" arm added: it needs a real scan (a lecturer can set Hard in Edit overview). GLB compression skipped: repo models are 2.3–2.9 MB, under the 10 MB target.
- 2026-12-06: Two typefaces only: Source Serif 4 for headings, Atkinson Hyperlegible for everything else (IBM Plex Mono dropped). "Sites A–D" button renamed "Puncture sites"; the site list shows only while it is on.
- 2026-12-06: Quiz cases live on the volume (`cases.json`, seeded from the repo once). Lecturers add, edit and delete them at the bottom of each arm page; students read them. A case made on an arm page shows only on that arm; the shipped cases are shared by all arms (owner choice). The form edits text only: existing 3D highlights are kept, new cases have none.
- 2026-12-06: Quality gate MIN_ARM_FRACTION 0.20 → 0.08. Probe: our own example photo, framed edge to edge with elbow and fist, scored 0.20 and smaller framings (0.10–0.16) failed 'Move closer' with vein signal 8× the gate; a whole forearm can't cover 20% of a 4:3 frame. Tap help now says 'just below the tourniquet' (a tap on the tourniquet finds no skin, a tap above it cuts out only the upper arm).
