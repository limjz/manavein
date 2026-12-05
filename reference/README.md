# Reference code (working prototype, 5 Dec 2026)

Port these into the real repo; do not rewrite the algorithms from scratch. All four scripts were run end to end on `samples/demo_arm.glb` and give 15 vein segments and sites A–D.

pipeline/ (Python 3.11+, `pip install -r requirements.txt`)
- 0_cutout.py: arm-only cut-out from a phone photo with two taps (step 3B)
- 1_render_front.py: front render with per-pixel UV, normal and depth (step 6.1)
- 2_trace_bake.py: vein trace from the 3D shape plus the baked vein-map texture (steps 6.2–6.5)
- 3_auto_sites.py: automatic sites A–D, elbow and wrist lines, and vein points for pin feedback (step 7)

catalog-prototype/: the "ManaVein Catalog" artifact, a single HTML file plus assets
- In the artifact the GLBs load from `/_blob/...` URLs. Locally, change `GLB1` to `arm01.glb` and `GLB4` to `arm04.glb`.
- Has pages for the catalog, arm detail (viewer, vein map, sites, pin feedback with vein distance) and GLB upload, plus the Student/Lecturer switch.
