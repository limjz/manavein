# hi3d.ai (Hitem3D) API — what we use

Read on 2026-12-05 from docs.hi3d.ai (quickstart, get-token, create-task, query-task, pricing, process, FAQ).
Client: `backend/app/providers.py` (`Hi3dProvider`). Tests use fake HTTP only; **no real call without the owner's typed approval.**

| Item | Value |
|---|---|
| Base URL | `https://api.hitem3d.ai` |
| Token | `POST /open-api/v1/auth/token`, header `Authorization: Basic base64(AccessKey:SecretKey)`, `Content-Type: application/json`, no body → `data.accessToken` (Bearer). Lifetime not stated: we fetch a new token per run |
| Keys | platform.hi3d.ai/console/apiKey; Secret shown once; up to 10 keys |
| Submit | `POST /open-api/v1/submit-task`, **multipart**: `images` (file; png/jpeg/jpg/webp, ≤ 20 MB), `request_type=3` (mesh + texture), `model`, `resolution`, `format=2` (GLB). Optional: `face`, `pbr` (default 1), `rmbg` (default 1, server-side background removal), `shading` |
| Models / resolutions | v1.5: 512, 1024, 1536, 1536pro · v2.0: 1536, 1536pro · v2.1: 1536fast, 1536pro · v3.0: 2048quality, 2048master |
| Poll | `GET /open-api/v1/query-task?task_id=` → `data.state`: created, queueing, processing, success (`data.url`, valid 1 h), failed |
| Errors | business `code` must be 200. 30010000 = balance not enough; 5001001 = generate failed (refunded); 10031001 = file > 20 MB; 10031003 resolution invalid; 10031006 model invalid |
| Price | 1 credit = USD 0.02. Image→3D incl. texture + PBR: v2.1 1536fast **25**; v2.1 1536pro 45; v3.0 2048quality **45**; v3.0 2048master 145; v1.5 512 15 (no PBR) |
| Billing | Deducted at submit, refunded on failure; validation errors free |
| Limits | 50 concurrent tasks; request rate not stated; server timeout 60 min (we stop polling at 10 min) |
| Multi-view | same endpoint, `multi_images` ×2–4 + `multi_images_bit` (front, back, left, right) — not used |

**Not stated in the docs (open):** token lifetime, data retention of uploads/outputs, how PNG alpha is handled, pixel limits,
whether the website "Flash" setting equals any API model/resolution.

**Our settings (Railway variables):** `HI3D_MODEL`, `HI3D_RESOLUTION`, `HI3D_CREDITS_PER_RUN` — chosen after one owner-approved
test run. Credit guard: `/data/credits.json` starts at 200, keeps one run in reserve.
