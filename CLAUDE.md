# CLAUDE.md — ManaVein

Rules for Claude Code when working in this repo. Current state: `docs/NOW.md` (printed at session start; keep it updated, max 40 lines). Read this file first, then `docs/PLAN.md` for the product, workflow and algorithms.
If this file and PLAN.md disagree, **this file wins** for how to work. PLAN.md wins for what to build.

## What we are building

ManaVein is a phlebotomy **training** web app:
1. A lecturer captures one arm photo.
2. The app cuts out the arm and gets a 3D model from hi3d.ai.
3. It traces the raised veins on the model and picks practice sites A–D.
4. It adds the arm to a catalog where students rotate the model and practise placing a needle pin.

It is **not a medical device**. Every page shows "Training use only, not for patient care."

## Decisions to confirm with me before building on them

These are my defaults. If one blocks you, ask once, then go ahead with the default and log it in `docs/DECISIONS.md`.

| Topic | Default |
|---|---|
| Backend | Python 3.11+, FastAPI, SQLAlchemy 2, Alembic migrations |
| Database | SQLite in dev; Postgres in production (same models, no SQLite-only features) |
| Jobs | One background worker process for the pipeline (cut-out → hi3d → trace → sites); a simple DB-backed job table, no Redis until needed |
| Frontend | Plain HTML + ES modules + CSS, **no build step**. model-viewer 3.5.0 from cdn.jsdelivr.net. Switch to Vite + TypeScript only when the frontend passes about 8 pages or 3,000 lines of JS; ask me first |
| Hosting | Laptop + Cloudflare Tunnel for the demo; production host decided later |
| 3D provider | hi3d.ai direct API, behind a provider interface with a `mock` implementation |

## Repo map

```
pipeline/manavein/   Python package: cutout, render, trace, bake, sites, importer, cli
backend/app/         FastAPI app: api/, models/, services/, providers/, worker.py, security/
web/                 Static frontend served by the backend: catalog, arm, capture, upload, admin pages
reference/           Working prototype code. Port from here; do not edit it
samples/             demo_arm.glb (consented) for tests and mock provider
private/             Gitignored. Original photos and consent records. Never commit, never serve
storage/             Gitignored. Generated models, vein maps, thumbnails
docs/                PLAN.md, DECISIONS.md, PRIVACY.md, VALIDATION.md, API.md
```

## Commands

Create these in P0 and keep them working:

```bash
make setup      # venv + pip install -r requirements (pinned) + pre-commit install
make dev        # backend on :8000 (serves web/) + worker, HI3D_PROVIDER=mock
make test       # pytest -q
make lint       # ruff check . && ruff format --check .
make audit      # pip-audit
manavein import samples/demo_arm.glb   # must reproduce Arm 04: ~15 segments, sites A-D
```

Run `make lint test` before every commit. Run `make audit` before every PR.

## How to work

1. **Small steps.** One feature per branch (`feature/<name>`), one PR, never push to `main`.
2. **Plan, then code.** For anything over ~50 lines, write a short plan in the PR description first: files touched, how you'll test it.
3. **Port, don't reinvent.** The algorithms in `reference/pipeline/` are proven on real models. Wrap them in clean functions with tests, keep their numbers (thresholds, sigmas, bands) unless a test shows a reason to change, and log any change in DECISIONS.md.
4. **Tests come with the code.** Each pipeline step has a unit test. Use a synthetic bumpy cylinder for the trace and `samples/demo_arm.glb` for an end-to-end test. Each API route needs a test for the happy path, plus one test per role it must refuse.
5. **No silent fallbacks.** If a step fails (no arm found, too few veins, model rotated), set a clear status and reason on the record and show it in the UI. Never save a guessed result as if it were real.
6. **Ask me before:** adding a dependency that isn't small and well known, adding a paid service, changing the stack or the data model in a way that needs a migration on real data, deleting anything in `private/` or `storage/`, or making a paid API call.
7. When you finish a task, reply with: what changed, how you tested it, and anything left undone. Don't claim something works without having run it.

## Hard rules

### Money
- **Never call the paid hi3d API without my typed approval in the chat.** Use `HI3D_PROVIDER=mock` for development and tests.
- The real provider enforces a credit counter (starting 200) stored in the DB, shows the cost before each run, requires lecturer confirmation, refuses runs that would go below the reserve (1 run), and enforces `MAX_COST_PER_DAY_USD`.
- Read docs.hi3d.ai and confirm the auth, endpoints and field names before writing the real client. Record what you found in `docs/API.md`. Never guess parameters.

### Secrets
- Keys live in `.env` only, read through one settings module. Commit `.env.example` with empty values.
- Never log keys, tokens, cookies or full request bodies to the provider.
- Never put a key in frontend code or in a URL.

### Personal data (arm photos and vein patterns are biometric, health-adjacent data)
- **Consent first.** No capture or upload without a consent record: volunteer code, consent version, date, the person who captured it, and provider disclosure (hi3d.ai, Math Magic, China).
- Use volunteer codes (`V-001`), never names, anywhere outside `private/`.
- Strip EXIF and send only the arm cut-out to the provider, never the full photo.
- Delete original photos 30 days after import (scheduled job). Keep the model and vein map until consent is withdrawn.
- **Withdrawal deletes everything** for that volunteer: photos, GLB, textures, thumbnails, DB rows. Leave an audit entry without personal data.
- `private/` and `storage/` are never served directly. Files go out through an authorised route or short-lived signed URLs.

## Security requirements (this is part of the pitch, so do them properly)

**Auth**
- Session cookies: HttpOnly, Secure, SameSite=Lax.
- Passwords hashed with argon2id.
- Login rate limit and lockout after repeated failures.
- CSRF token on every state-changing request.

**Roles**
- `student`: view and practise.
- `lecturer`: capture, upload, edit, delete their arms.
- `admin`: users, plus everything a lecturer can do.

**Authorisation**
- Check on **every** route, server side, including **object level**: a lecturer edits only arms they're allowed to. Hiding a button in the UI is not access control.
- Write a test for each refusal.

**Uploads**
- **Images:** JPEG/PNG/HEIC only, ≤ 15 MB. Check magic bytes, decode and re-encode server side, strip metadata, cap the pixel count.
- **GLB:** ≤ 50 MB. Check the magic bytes are `glTF` version 2.
- **GLB checks:** parse the JSON chunk with size limits. Reject external URIs and embedded scripts or extensions you don't need. Require a base-colour texture. Cap vertex count and texture size.
- Store every file under a random name. Never use the user's file name in a path.

**Web**
- Insert user text with `textContent` only, never `innerHTML`.
- CSP allowing only self and cdn.jsdelivr.net, plus `X-Content-Type-Options: nosniff` and `Referrer-Policy: same-origin`.
- No inline event handlers.

**API**
- Pydantic validation on every input.
- Pagination limits on every list.
- Generic error messages to the client, details only in server logs.
- Rate limits on upload and generate.

**Audit log**
- Log: login, capture, upload, generate (with credits), edit sites, delete, consent withdrawal, role change.
- Each entry records who, what and when, and no photo content.

**Dependencies**
- Pinned versions.
- `pip-audit` in CI.
- Dependabot or the equivalent turned on.

## Product rules (do not change without asking)

**Capture recipe**
- Tourniquet on, fist made, light from above, plain cloth, no flash, one front photo.
- Arm cut-out with two taps: elbow and fist.
- hi3d.ai single image, **Flash**.
- Multi-view is future work, behind a flag.

**Quality gate before any paid call**
- Arm found and big enough in the frame.
- Sharp, and properly exposed.
- Background check: no wood, no skin-coloured background.
- Vein signal ≥ 25 (PLAN appendix A.1). Below the gate: tell the user how to retake, and upload nothing.

**Normalize before tracing (PLAN step 5)**
- Make the model upright (PCA), then find the front (the strongest vein response of 8 views).
- If the trace finds fewer than 5 segments, mark the arm "needs review, model may be rotated". Do not publish it.

**Vein map**
- Traced from the 3D shape (normals), not from colour.
- Veins on sides that came from no photo are marked `generated` and shown dashed or hidden.

**Sites A–D**
- Picked automatically (PLAN appendix A.6). Missing sites are reported as missing, never invented.
- Lecturers can move, rename or delete sites.

**Pin feedback**
- Two checks: zone, from the elbow and wrist lines, and distance to the nearest traced vein (PLAN appendix A.4).
- Label the distance as an estimate.

**Honesty in the UI**
- Show coverage (photo vs generated) on every arm.
- Show palpation status: "Checked by palpation" is set only by a lecturer.
- Show "Sample" on any placeholder data.

## Code style

**Python**
- ruff (lint + format), type hints everywhere, small pure functions in `pipeline/` (input arrays/paths → output, no globals).
- Logging through `logging`, not `print`.

**JavaScript**
- ES modules, no globals except one `app` namespace.
- `async`/`await`, with every `fetch` wrapped so failures are shown to the user.
- Accessible buttons (`<button>`, `aria-pressed` for toggles), visible focus.

**General**
- Names in plain English.
- Comments explain *why*, not *what*.
- No dead code, no commented-out blocks.

## Definition of done (every task)

- [ ] Works locally with `make dev` on desktop and a phone-sized screen
- [ ] Tests added and `make lint test` pass
- [ ] No secrets, photos or personal data in the diff
- [ ] Authorisation checked server side for any new route
- [ ] Errors shown to the user in plain language
- [ ] `docs/DECISIONS.md` updated if you made a choice this file or PLAN.md doesn't settle
