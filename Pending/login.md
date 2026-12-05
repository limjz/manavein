# Pending: login / access control for the catalog site

Status: **partly done** (2026-12-06): Lecturer mode is protected by a server-checked team passcode. Per-person accounts still open. Raised 2026-12-05. Not in the hackathon cut; decide before sharing the link beyond the team and judges.

## Problem
- The site is static and public on Cloudflare Pages. Anyone with the link can open every arm: `model.glb`, `veinmap.jpg`, `meta.json`.
- The Student/Lecturer switch is only a button. It shows or hides parts of the page and **protects nothing**. Anyone can click "Lecturer", and every file is fetchable directly anyway.
- Arm models and vein maps are personal (biometric-like) data (PLAN section 8).

## Already done
- Consent details (volunteer code, consent date, form version, photo deletion date) are **not** in public files. They live in `private/<arm-id>/consent.json` on the team laptop (gitignored).
- Current volunteer (Arm 04, a teammate) has agreed to have the arm on a public page. See docs/DECISIONS.md.

## Done (2026-12-06)
- Team passcode (`TEAM_PASSCODE`, Railway variable) checked on the server for every lecturer route; wrong-try lockout; refusal tests.
- Limits: one shared secret (no per-person audit trail, no roles); if it leaks, change the variable.

## Options
| Option | Effort | Protects the files? | Notes |
|---|---|---|---|
| **Cloudflare Access** (Zero Trust) in front of the Pages site | ~15 min, no code | **Yes**, at the edge, before any file is served | Email one-time-PIN login; allow-list team, judges, lecturers. Free tier covers small teams (**verify** current user limit). Best fit for a static site. |
| JavaScript login page on the static site | ~1 h | **No**, files are still public URLs | Theatre only. Don't do this. |
| Real accounts (backend + DB, roles student/lecturer/admin) | days | Yes | PLAN section 6 "Later" schema + section 8 controls. Needed once lecturers upload/edit from the browser. |

## Recommendation
1. Now / before wider sharing: put **Cloudflare Access** in front of the site (email PIN, allow-list). Roles still only cosmetic, so say so.
2. Later (post-hackathon P-phase): real accounts with roles when uploads/edits move into the browser.

## Pitch line
"Lecturer mode in this demo is a view switch, not access control. Consent records never leave the team laptop; the next step is Cloudflare Access in front of the site, then real accounts with roles."
