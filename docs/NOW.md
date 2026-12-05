# NOW

Max 40 lines. Current state only. Printed into Claude's context at session start (`.claude/settings.json` hook).

**Last updated:** 2026-12-06 · **Deadline:** Sun 6 Dec 2026, 12:00 (live demo URL)

## Live

- Railway: https://manavein-production.up.railway.app (volume `/data`, `HI3D_PROVIDER=mock`).
- Cloudflare `manavein.limjz.workers.dev`: old static backup, builds disconnected.

## Done

- Lecturer mode (team passcode), Capture flow (consent → guide → photo → taps → quality gate →
  cut-out → mock/hi3d generate → traced arm), Upload GLB, edit overview, delete arm.
- UI: top bar = Catalog + Student/Lecturer; Capture (camera icon) + Upload GLB beside the
  heading; Upload File page with back link; top banner removed (owner request).

## Doing

- `feature/vein-names` (not yet committed): named veins, required arm side + thumb marker, new site texts,
  pin feedback without mm, 60 s tourniquet timer, training disclaimer on the arm page.

## Next

- Real hi3d run: set HI3D_* in Railway, then typed approval in chat (200 credits, 1 run reserve).
- Quiz/flashcards (discuss first). Student page polish if time.

## Rules to remember

- Never call paid hi3d without typed approval. Never commit secrets/photos.
- Stack UI changes onto one open PR until the owner merges it.

## Known gaps

- Live Arm 01/04 on the Railway volume keep the old data (no vein names) until deleted and re-uploaded.
- Vein names are position estimates; not checked by palpation.
- 30-day original-photo deletion job not built. Jobs are in memory (restart loses a running job).
