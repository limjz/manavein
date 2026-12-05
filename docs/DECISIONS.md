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
