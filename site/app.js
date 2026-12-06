// ManaVein page logic. Routes: #catalog, #<arm-id>, #capture, #upload (last two: Lecturer mode).
// User text always goes in with textContent. Every fetch goes through api(), which turns failures into messages.
const app = { role: 'student', arm: null, pin: null, placing: false, veinOn: false, origTex: null, veinTex: null };
const $ = (id) => document.getElementById(id);
const PASS_KEY = 'manavein-pass';
const STATUS = { ready: 'Vein map ready', none: 'No veins found', review: 'Needs review: model may be rotated' };
const DIFF = { easy: 'Easy', medium: 'Medium', hard: 'Hard', unrated: 'Unrated' };
const SIDE = { left: 'Left', right: 'Right', unknown: 'Not recorded' };

function el(tag, cls, txt) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (txt != null) e.textContent = txt;
  return e;
}
const pill = (cls, txt) => el('span', 'pill ' + cls, txt);
const show = (node, on) => node.classList.toggle('hidden', !on);

async function api(path, opts = {}) {
  const headers = { ...(opts.headers || {}) };
  const pass = sessionStorage.getItem(PASS_KEY);
  if (pass) headers['X-Team-Passcode'] = pass;
  let r;
  try {
    r = await fetch(path, { ...opts, headers });
  } catch {
    throw new Error('Cannot reach the server. Check the connection and try again.');
  }
  const type = r.headers.get('content-type') || '';
  const body = type.includes('json') ? await r.json().catch(() => ({})) : null;
  if (!r.ok) {
    if (r.status === 401 && app.role === 'lecturer') setRole('student');
    const fallback = r.status === 404 || r.status === 405 ? 'This needs the live demo server.' : `Server error (${r.status}).`;
    throw new Error((body && body.error) || fallback);
  }
  return body ?? r;
}
const sleep = (ms) => new Promise((res) => setTimeout(res, ms));

// ---------- role / passcode ----------
function setRole(r) {
  app.role = r;
  if (r === 'student') sessionStorage.removeItem(PASS_KEY);
  $('r-stu').setAttribute('aria-pressed', String(r === 'student'));
  $('r-lec').setAttribute('aria-pressed', String(r === 'lecturer'));
  document.querySelectorAll('.lect').forEach((x) => show(x, r === 'lecturer'));
  const h = location.hash;
  if (r === 'student' && (h === '#capture' || h === '#upload')) location.hash = '#catalog';
  else if (app.arm) renderArm(app.arm);
}
$('r-stu').addEventListener('click', () => setRole('student'));
$('r-lec').addEventListener('click', () => {
  if (app.role === 'lecturer') return;
  $('pass-err').textContent = '';
  $('pass-in').value = '';
  $('pass-in').type = 'password';
  $('pass-eye').setAttribute('aria-pressed', 'false');
  $('eye-slash').classList.add('hidden');
  $('pass-dlg').showModal();
});
$('pass-eye').addEventListener('click', () => {
  const show = $('pass-in').type === 'password';
  $('pass-in').type = show ? 'text' : 'password';
  $('pass-eye').setAttribute('aria-pressed', String(show));
  $('pass-eye').setAttribute('aria-label', show ? 'Hide passcode' : 'Show passcode');
  $('eye-slash').classList.toggle('hidden', !show);
});
$('pass-cancel').addEventListener('click', () => $('pass-dlg').close());
$('pass-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  sessionStorage.setItem(PASS_KEY, $('pass-in').value);
  try {
    await api('/api/auth/check', { method: 'POST' });
    $('pass-dlg').close();
    setRole('lecturer');
  } catch (err) {
    sessionStorage.removeItem(PASS_KEY);
    $('pass-err').textContent = err.message === 'This needs the live demo server.' ? 'Lecturer mode needs the live demo server.' : err.message;
  }
});

// ---------- overview fields (shared by capture, upload, edit) ----------
function overviewFields(box, v = {}) {
  box.replaceChildren();
  const f = el('div');
  f.style.display = 'grid';
  f.style.gap = '12px';
  const input = (id, label, tag, val, max) => {
    const d = el('div');
    const l = el('label', null, label);
    l.htmlFor = id;
    const i = el(tag);
    i.id = id;
    if (tag === 'input') i.type = 'text';
    i.maxLength = max;
    i.value = val || '';
    d.append(l, i);
    return d;
  };
  const select = (id, label, opts, val) => {
    const d = el('div');
    const l = el('label', null, label);
    l.htmlFor = id;
    const s = el('select');
    s.id = id;
    Object.entries(opts).forEach(([k, t]) => {
      const o = el('option', null, t);
      o.value = k;
      s.append(o);
    });
    s.value = val;
    d.append(l, s);
    return d;
  };
  const p = box.id + '-';
  const two = el('div', 'two');
  two.append(select(p + 'side', 'Arm side', SIDE, v.arm_side || 'unknown'), select(p + 'diff', 'Difficulty', DIFF, v.difficulty || 'unrated'));
  f.append(
    input(p + 'title', 'Title', 'input', v.title, 120),
    input(p + 'desc', 'Description (what students should notice)', 'textarea', v.desc, 1000),
    two,
    input(p + 'notes', 'Teaching notes', 'textarea', v.notes, 2000),
  );
  box.append(f);
  return () => ({
    title: $(p + 'title').value.trim(),
    desc: $(p + 'desc').value.trim(),
    notes: $(p + 'notes').value.trim(),
    arm_side: $(p + 'side').value,
    difficulty: $(p + 'diff').value,
  });
}

// ---------- catalog ----------
async function renderGrid() {
  const g = $('grid');
  g.replaceChildren(el('p', 'lockmsg', 'Loading…'));
  let arms;
  try {
    arms = (await api('catalog.json')).arms;
  } catch (e) {
    g.replaceChildren(el('p', 'lockmsg', e.message));
    return;
  }
  g.replaceChildren();
  if (!arms.length) g.append(el('p', 'lockmsg', 'No arms yet.'));
  arms.forEach((a) => {
    const c = el('a', 'card');
    c.href = '#' + a.id;
    const im = el('img');
    im.src = a.thumb;
    im.alt = 'Front view of ' + (a.title || a.id);
    const b = el('div', 'b');
    b.append(el('h2', null, a.title || 'Untitled ' + a.id), el('p', null, a.desc || 'No description yet.'));
    const m = el('div', 'meta');
    m.append(pill('p-' + (a.difficulty === 'unrated' ? 'review' : a.difficulty), DIFF[a.difficulty]), pill('p-' + a.status, STATUS[a.status]));
    if (a.sample) m.append(el('span', 'sample', 'Sample (mock model)'));
    m.append(el('small', null, SIDE[a.arm_side] + ' · ' + a.created));
    b.append(m);
    c.append(im, b);
    g.append(c);
  });
}

function setView(v) {
  $('grid').classList.remove('small', 'list');
  if (v !== 'medium') $('grid').classList.add(v);
  document.querySelectorAll('.vbtn').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.view === v)));
  localStorage.setItem('manavein-view', v);
}
document.querySelectorAll('.vbtn').forEach((b) => b.addEventListener('click', () => setView(b.dataset.view)));
setView(['small', 'list'].includes(localStorage.getItem('manavein-view')) ? localStorage.getItem('manavein-view') : 'medium');

// ---------- arm page ----------
const mv = $('mv');
function dl(id, rows) {
  const d = $(id);
  d.replaceChildren();
  rows.forEach(([k, v]) => d.append(el('dt', null, k), el('dd', null, v)));
}
function setFb(cls, title, text) {
  const f = $('fb');
  f.className = 'fb ' + (cls || '');
  f.replaceChildren();
  if (title) f.append(el('b', null, title), document.createTextNode(text));
}
function showSites(on) {
  document.querySelectorAll('.hs:not(.pin)').forEach((h) => h.classList.toggle('on', on && !h.dataset.missing));
  $('b-sites').setAttribute('aria-pressed', String(on));
}
async function setVeins(on) {
  try {
    const slot = mv.model.materials[0].pbrMetallicRoughness.baseColorTexture;
    if (!app.origTex) app.origTex = slot.texture;
    if (on && !app.veinTex) app.veinTex = await mv.createTexture(`models/${app.arm.id}/${app.arm.veinmap}`);
    slot.setTexture(on ? app.veinTex : app.origTex);
    app.veinOn = on;
    $('b-veins').setAttribute('aria-pressed', String(on));
    $('b-veins').title = on ? 'Hide vein map' : 'Show vein map';
  } catch {
    setFb('warn', 'Vein map unavailable. ', 'The model has not finished loading.');
  }
}

function renderArm(m) {
  $('d-title').textContent = m.title || 'Untitled ' + m.id;
  $('d-desc').textContent = m.desc || '';
  const p = $('d-pills');
  p.replaceChildren(pill('p-' + m.status, STATUS[m.status]));
  if (m.sample) p.append(el('span', 'sample', 'Sample (mock model)'));
  const fromPhoto = m.coverage && m.coverage.front === 'photo';
  $('s-caption').textContent =
    `${{ left: 'Left forearm', right: 'Right forearm' }[m.arm_side] || 'Forearm'}, tourniquet applied, fist made. ` +
    (fromPhoto ? 'Front from the photo; the other sides are AI-generated. ' : 'All sides AI-generated. ') +
    `${m.segments} vein segments traced. ` +
    (m.palpation_checked ? 'Checked by palpation.' : 'Not yet checked by palpation.');
  dl('s-over', [
    ['Difficulty', DIFF[m.difficulty]],
    ['Arm', SIDE[m.arm_side]],
    ['Vein segments', String(m.segments)],
    ['Added', m.created],
    ['Teaching notes', m.notes || '—'],
  ]);
  const s = $('s-sites');
  s.replaceChildren();
  const VERDICT = { good: ['v-good', 'Good first choice'], acceptable: ['v-ok', 'Acceptable'], possible: ['v-ok', 'Possible, veins roll'], avoid: ['v-avoid', 'Avoid'] };
  m.sites.forEach((x) => {
    const [cls, txt] = VERDICT[x.verdict] || ['', x.verdict];
    const li = el('li');
    li.append(el('b', null, x.key), document.createTextNode(x.label), el('br'), el('span', cls, txt));
    s.append(li);
  });
  (m.missing_sites || []).forEach((k) => {
    const li = el('li', 'missing');
    li.append(el('b', null, k), document.createTextNode('No traced vein here, so no site was placed.'));
    s.append(li);
  });
  show($('b-edit'), app.role === 'lecturer');
  show($('b-del'), app.role === 'lecturer');
  if (app.role !== 'lecturer') closeEdit();
}

function closeEdit() {
  show($('edit-form'), false);
  show($('s-over'), true);
}
let readEdit = null;
$('b-edit').addEventListener('click', () => {
  readEdit = overviewFields($('edit-fields'), app.arm);
  $('e-palp').checked = !!app.arm.palpation_checked;
  $('edit-err').textContent = '';
  show($('edit-form'), true);
  show($('s-over'), false);
});
$('edit-cancel').addEventListener('click', closeEdit);
$('edit-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  try {
    const body = { ...readEdit(), palpation_checked: $('e-palp').checked };
    app.arm = await api(`/api/arms/${app.arm.id}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    closeEdit();
    renderArm(app.arm);
  } catch (err) {
    $('edit-err').textContent = err.message;
  }
});

$('b-del').addEventListener('click', () => {
  $('del-name').textContent = app.arm.title || app.arm.id;
  $('del-err').textContent = '';
  $('del-dlg').showModal();
});
$('del-cancel').addEventListener('click', () => $('del-dlg').close());
$('del-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  try {
    await api(`/api/arms/${app.arm.id}`, { method: 'DELETE' });
    $('del-dlg').close();
    location.hash = '#catalog';
  } catch (err) {
    $('del-err').textContent = err.message;
  }
});

async function openArm(id) {
  let m;
  try {
    m = await api(`models/${id}/meta.json`);
  } catch {
    $('d-title').textContent = 'Arm not found';
    $('d-desc').textContent = '';
    return;
  }
  app.arm = m;
  'ABCD'.split('').forEach((k) => {
    const hs = document.querySelector(`[slot=hotspot-${k}]`);
    const sp = m.sites.find((x) => x.key === k);
    if (!sp) {
      hs.dataset.missing = '1';
      return;
    }
    delete hs.dataset.missing;
    const pos = sp.position.join(' ');
    const nor = sp.normal.join(' ');
    hs.dataset.position = pos;
    hs.dataset.normal = nor;
    try {
      mv.updateHotspot({ name: 'hotspot-' + k, position: pos, normal: nor });
    } catch {}
  });
  const src = `models/${id}/${m.model}`;
  if (mv.getAttribute('src') !== src) mv.setAttribute('src', src);
  renderArm(m);
}

mv.addEventListener('load', () => {
  app.origTex = null;
  app.veinTex = null;
  app.veinOn = false;
  $('b-veins').setAttribute('aria-pressed', 'false');
  $('b-veins').title = 'Show vein map';
});
$('b-front').addEventListener('click', () => {
  mv.cameraOrbit = '0deg 80deg auto';
  mv.cameraTarget = 'auto auto auto';
});
$('b-veins').addEventListener('click', () => setVeins(!app.veinOn));
$('b-sites').addEventListener('click', () => showSites($('b-sites').getAttribute('aria-pressed') !== 'true'));
$('b-pin').addEventListener('click', () => {
  app.placing = !app.placing;
  $('b-pin').setAttribute('aria-pressed', String(app.placing));
  $('hint').textContent = app.placing ? 'Tap the arm where you would insert the needle.' : 'Drag to rotate. Pinch or scroll to zoom.';
});
function clearPin() {
  if (app.pin) app.pin.remove();
  app.pin = null;
  setFb();
}
$('b-clear').addEventListener('click', clearPin);
const SITE_FB = {
  A: ['good', 'A: good choice. ', 'Main vein in the inner-elbow area: central, straight and well supported. Confirm by palpation.'],
  B: ['warn', 'B: acceptable second option. ', 'Right area, but closer to the side of the arm and harder to anchor.'],
  C: ['warn', 'C: possible, not first choice. ', 'Mid forearm. Veins here roll more. Move up to the inner elbow if you can.'],
  D: ['bad', 'D: avoid. ', 'Near the wrist: tendons and nerves lie close to the surface.'],
};
document.querySelectorAll('.hs').forEach((h) =>
  h.addEventListener('click', (e) => {
    e.stopPropagation();
    const f = SITE_FB[h.slot.replace('hotspot-', '')];
    if (f) setFb(...f);
  }),
);
mv.addEventListener('click', (e) => {
  if (!app.placing || !app.arm) return;
  const hit = mv.positionAndNormalFromPoint(e.clientX, e.clientY); // client coordinates (PLAN problem table)
  if (!hit) {
    setFb('warn', 'Missed the arm. ', 'Tap directly on the skin surface.');
    return;
  }
  if (app.pin) app.pin.remove();
  const pin = el('button', 'hs on pin');
  pin.slot = 'hotspot-pin';
  pin.type = 'button';
  pin.dataset.position = hit.position.toString();
  pin.dataset.normal = hit.normal.toString();
  pin.append(el('i'), el('span', null, 'Your site'));
  mv.append(pin);
  app.pin = pin;
  app.placing = false;
  $('b-pin').setAttribute('aria-pressed', 'false');
  $('hint').textContent = 'Drag to rotate. Pinch or scroll to zoom.';
  const a = app.arm;
  const p = hit.position;
  const L = a.elbow_y - a.wrist_y;
  const t = (a.elbow_y - p.y) / L;
  let best = 1e9;
  (a.vein_points || []).forEach((v) => {
    best = Math.min(best, Math.hypot(v[0] - p.x, v[1] - p.y, v[2] - p.z));
  });
  const mm = Math.round((best / L) * 250); // estimate: assumes a 25 cm elbow-to-wrist length
  const onV = best < 0.025 * L;
  const nearV = best < 0.06 * L;
  const veinTxt = onV
    ? ' Your pin is on a traced vein.'
    : nearV
      ? ` Your pin is about ${mm} mm (estimate) from the nearest traced vein: move onto the vein.`
      : ` Your pin is not on a vein (about ${mm} mm away, estimate). Find the vein first.`;
  let zone;
  if (t < 0) zone = ['bad', 'Above the elbow line', 'Too close to the tourniquet. Move down to the inner elbow.'];
  else if (t < 0.35) zone = ['good', 'Inner elbow: a standard site', 'Confirm the vein by palpation before inserting.'];
  else if (t < 0.65) zone = ['warn', 'Forearm: possible, not first choice', 'Veins here roll more and are less anchored.'];
  else zone = ['bad', 'Near the wrist: avoid', 'Tendons and nerves lie close to the surface.'];
  const cls = zone[0] === 'good' && !onV ? 'warn' : zone[0];
  setFb(cls, zone[1] + (onV ? '. ' : ' (missed the vein). '), zone[2] + veinTxt);
});

// ---------- jobs ----------
async function followJob(jobId, progEl) {
  for (;;) {
    const j = await api(`/api/jobs/${jobId}`);
    progEl.textContent = j.state === 'running' ? `Working: ${j.step}…` : '';
    if (j.state === 'done') return j.arm_id;
    if (j.state === 'failed') throw new Error(j.error);
    await sleep(2000);
  }
}

// ---------- capture wizard ----------
const cap = { file: null, taps: [], captureId: null, readOverview: null };
function step(n) {
  for (let i = 1; i <= 6; i++) show($('cap-' + i), i === n);
  window.scrollTo(0, 0);
}
document.querySelectorAll('[data-back]').forEach((b) => b.addEventListener('click', () => step(+b.dataset.back)));

function resetCapture() {
  Object.assign(cap, { file: null, taps: [], captureId: null, readOverview: null });
  ['c-code', 'c-by', 'g-confirm'].forEach((id) => ($(id).value = ''));
  $('c-ok').checked = false;
  document.querySelectorAll('#guide input').forEach((c) => (c.checked = false));
  updateExample();
  $('g-prog').textContent = '';
  $('g-err').textContent = '';
  step(1);
}

$('cap-1').addEventListener('submit', (e) => {
  e.preventDefault();
  const code = $('c-code').value.trim();
  const by = $('c-by').value.trim();
  $('c-code-err').textContent = /^V-\d{3,}$/.test(code) ? '' : 'Use a volunteer code like V-005, not a name.';
  $('c-by-err').textContent = by ? '' : 'Enter your initials.';
  $('c-ok-err').textContent = $('c-ok').checked ? '' : 'Consent is required before taking a photo.';
  if (/^V-\d{3,}$/.test(code) && by && $('c-ok').checked) step(2);
});
// Step 2 example picture: built from layers so every tick combination has a matching photo.
const EX_FIX = {
  tq: 'tourniquet on, fist made',
  cloth: 'plain dark cloth',
  light: 'light from above',
  straight: 'phone straight above',
  frame: 'whole forearm in frame',
  jewel: 'watch removed',
};
function updateExample() {
  const ok = {};
  document.querySelectorAll('#guide input').forEach((c) => (ok[c.dataset.ex] = c.checked));
  const arm = (ok.tq ? 'tq' : 'open') + (ok.jewel ? '' : '-watch');
  document.querySelectorAll('.ex-arm').forEach((i) => i.classList.toggle('on', i.dataset.arm === arm));
  $('ex').classList.toggle('ok-cloth', ok.cloth);
  const tf = [];
  if (!ok.straight) tf.push('perspective(900px) rotateX(24deg) rotateZ(-7deg) scale(1.2)');
  if (!ok.frame) tf.push('scale(1.75)');
  const scene = $('ex-scene');
  scene.style.transformOrigin = ok.frame ? '50% 50%' : '82% 28%';
  scene.style.transform = tf.join(' ') || 'none';
  scene.style.filter = ok.light ? 'none' : 'brightness(.55) saturate(.75) sepia(.25)';
  const todo = Object.keys(EX_FIX).filter((k) => !ok[k]).map((k) => EX_FIX[k]);
  $('ex-cap').textContent = todo.length
    ? `Example (AI-generated): still to fix: ${todo.join(', ')}.`
    : 'Example (AI-generated): this is what a good photo looks like.';
}
document.querySelectorAll('#guide input').forEach((c) => c.addEventListener('change', updateExample));
updateExample();

$('cap-2').addEventListener('submit', (e) => {
  e.preventDefault();
  const all = [...document.querySelectorAll('#guide input')].every((c) => c.checked);
  $('guide-err').textContent = all ? '' : 'Tick every item before taking the photo.';
  if (all) step(3);
});

function onPhoto(f) {
  if (!f) return;
  if (f.size > 15 * 1024 * 1024) {
    $('ph-err').textContent = 'The photo is larger than 15 MB.';
    return;
  }
  $('ph-err').textContent = '';
  cap.file = f;
  cap.taps = [];
  drawTaps();
  const img = $('tap-img');
  img.onerror = () => {
    // Some browsers cannot preview HEIC; the server can still read it, but taps need a preview.
    $('ph-err').textContent = 'This browser cannot show the photo. Take it again as JPEG (camera setting "Most compatible").';
    step(3);
  };
  img.src = URL.createObjectURL(f);
  $('check-fb').className = 'fb';
  $('check-fb').replaceChildren();
  step(4);
}
function fromInput(e) {
  const f = e.target.files[0];
  e.target.value = '';
  onPhoto(f);
}
$('ph-cam').addEventListener('change', fromInput);
$('ph-file').addEventListener('change', fromInput);

// Phones: the file input with capture= opens the native camera app. Laptops ignore capture=,
// so they get a live webcam preview instead.
let camStream = null;
function stopCam() {
  if (camStream) camStream.getTracks().forEach((t) => t.stop());
  camStream = null;
  $('cam-video').srcObject = null;
}
$('ph-take').addEventListener('click', async () => {
  $('ph-err').textContent = '';
  if (matchMedia('(pointer: coarse)').matches || !navigator.mediaDevices?.getUserMedia) {
    $('ph-cam').click();
    return;
  }
  try {
    camStream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: 'environment', width: { ideal: 1920 }, height: { ideal: 1080 } },
      audio: false,
    });
  } catch (err) {
    $('ph-err').textContent =
      err.name === 'NotAllowedError'
        ? 'Camera permission was refused. Allow the camera in the browser, or use Choose file.'
        : 'No camera found. Use Choose file instead.';
    return;
  }
  $('cam-err').textContent = '';
  $('cam-video').srcObject = camStream;
  $('cam-dlg').showModal();
});
$('cam-snap').addEventListener('click', () => {
  const v = $('cam-video');
  if (!v.videoWidth) {
    $('cam-err').textContent = 'The camera is still starting. Try again in a moment.';
    return;
  }
  const c = document.createElement('canvas');
  c.width = v.videoWidth;
  c.height = v.videoHeight;
  c.getContext('2d').drawImage(v, 0, 0);
  c.toBlob(
    (b) => {
      $('cam-dlg').close();
      onPhoto(new File([b], 'camera.jpg', { type: 'image/jpeg' }));
    },
    'image/jpeg',
    0.92,
  );
});
$('cam-cancel').addEventListener('click', () => $('cam-dlg').close());
$('cam-dlg').addEventListener('close', stopCam);

function drawTaps() {
  document.querySelectorAll('#tapwrap .tap').forEach((t) => t.remove());
  cap.taps.forEach(([x, y], i) => {
    const t = el('div', 'tap ' + (i ? 'fist' : 'elbow'));
    t.style.left = x * 100 + '%';
    t.style.top = y * 100 + '%';
    t.append(el('span', null, i ? 'Fist' : 'Elbow'));
    $('tapwrap').append(t);
  });
  $('tap-help').replaceChildren(
    ...(cap.taps.length === 0
      ? [document.createTextNode('Tap the '), el('b', null, 'inner elbow'), document.createTextNode('.')]
      : cap.taps.length === 1
        ? [document.createTextNode('Now tap the '), el('b', null, 'fist'), document.createTextNode('.')]
        : [document.createTextNode('Both marked. Check the photo, or reset the taps.')]),
  );
  $('tap-go').disabled = cap.taps.length < 2;
}
$('tap-img').addEventListener('click', (e) => {
  if (cap.taps.length >= 2) return;
  const r = e.target.getBoundingClientRect();
  cap.taps.push([(e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height]);
  drawTaps();
});
$('tap-reset').addEventListener('click', () => {
  cap.taps = [];
  drawTaps();
});
$('cap-4').addEventListener('submit', async (e) => {
  e.preventDefault();
  if (cap.taps.length < 2) return;
  const fd = new FormData();
  fd.append('photo', cap.file);
  fd.append('volunteer_code', $('c-code').value.trim());
  fd.append('captured_by', $('c-by').value.trim());
  fd.append('public_ok', 'true');
  const [[ex, ey], [fx, fy]] = cap.taps;
  Object.entries({ elbow_x: ex, elbow_y: ey, fist_x: fx, fist_y: fy }).forEach(([k, v]) => fd.append(k, v.toFixed(4)));
  $('tap-go').disabled = true;
  show($('check-prog'), true);
  const fb = $('check-fb');
  try {
    const r = await api('/api/captures', { method: 'POST', body: fd });
    if (!r.passed) {
      fb.className = 'fb bad';
      const ul = el('ul', 'reasons');
      r.reasons.forEach((x) => ul.append(el('li', null, x)));
      fb.replaceChildren(el('b', null, 'Photo not accepted. Nothing was kept or uploaded.'), ul);
      return;
    }
    cap.captureId = r.capture_id;
    const blob = await (await api(`/api/captures/${r.capture_id}/cutout.png`)).blob();
    $('cut-img').src = URL.createObjectURL(blob);
    $('cut-scores').textContent = `Vein signal ${r.scores.vein_signal} (gate 25) · sharpness ${r.scores.sharpness} · arm fills ${Math.round(r.scores.arm_fraction * 100)}% of the photo`;
    cap.readOverview = overviewFields($('cap-fields'));
    step(5);
  } catch (err) {
    fb.className = 'fb bad';
    fb.replaceChildren(el('b', null, err.message));
  } finally {
    show($('check-prog'), false);
    $('tap-go').disabled = cap.taps.length < 2;
  }
});
$('cap-5').addEventListener('submit', async (e) => {
  e.preventDefault();
  step(6);
  try {
    const c = await api('/api/credits');
    $('credit-line').textContent =
      c.provider === 'hi3d' && c.per_run
        ? `Costs ${c.per_run} credits; ${c.remaining} left (one run is kept in reserve).`
        : 'Not set up on this server yet (needs the hi3d settings).';
  } catch (err) {
    $('credit-line').textContent = err.message;
  }
});
document.querySelectorAll('input[name=mode]').forEach((r) => r.addEventListener('change', () => show($('real-box'), r.value === 'real' && r.checked)));
$('cap-6').addEventListener('submit', async (e) => {
  e.preventDefault();
  const real = document.querySelector('input[name=mode]:checked').value === 'real';
  $('g-err').textContent = '';
  if (real && $('g-confirm').value !== 'GENERATE') {
    $('g-err').textContent = 'Type GENERATE to confirm a real hi3d.ai run.';
    return;
  }
  $('g-go').disabled = true;
  try {
    const body = { capture_id: cap.captureId, real, confirm: real ? 'GENERATE' : '', overview: cap.readOverview() };
    const { job_id } = await api('/api/generate', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    const armId = await followJob(job_id, $('g-prog'));
    location.hash = '#' + armId;
  } catch (err) {
    $('g-err').textContent = err.message;
  } finally {
    $('g-go').disabled = false;
  }
});

// ---------- upload GLB ----------
let readUpload = null;
$('upform').addEventListener('submit', async (e) => {
  e.preventDefault();
  const f = $('u-file').files[0];
  $('u-err').textContent = '';
  $('u-file-err').textContent = !f ? 'Choose a .glb file.' : f.size > 50 * 1024 * 1024 ? 'The file is larger than 50 MB.' : '';
  if (!f || f.size > 50 * 1024 * 1024) return;
  if (!/^V-\d{3,}$/.test($('u-code').value.trim())) return ($('u-err').textContent = 'Use a volunteer code like V-006, not a name.');
  if (!$('u-by').value.trim()) return ($('u-err').textContent = 'Enter your initials.');
  if (!$('u-ok').checked) return ($('u-err').textContent = 'Confirm that consent has been signed.');
  const fd = new FormData();
  fd.append('glb', f);
  fd.append('overview', JSON.stringify(readUpload()));
  fd.append('volunteer_code', $('u-code').value.trim());
  fd.append('captured_by', $('u-by').value.trim());
  fd.append('public_ok', 'true');
  fd.append('from_front_photo', String($('u-front').checked));
  $('u-go').disabled = true;
  $('u-prog').textContent = 'Uploading…';
  try {
    const { job_id } = await api('/api/arms/upload', { method: 'POST', body: fd });
    const armId = await followJob(job_id, $('u-prog'));
    $('upform').reset();
    location.hash = '#' + armId;
  } catch (err) {
    $('u-err').textContent = err.message;
  } finally {
    $('u-go').disabled = false;
    $('u-prog').textContent = '';
  }
});

// ---------- routing ----------
function route() {
  const h = location.hash.replace('#', '') || 'catalog';
  ['catalog', 'arm', 'capture', 'upload'].forEach((p) => show($('page-' + p), false));
  $('nav-cat').classList.toggle('on', h === 'catalog');
  clearPin();
  app.placing = false;
  showSites(false);
  closeEdit();
  if ((h === 'capture' || h === 'upload') && app.role !== 'lecturer') {
    location.hash = '#catalog';
    return;
  }
  if (h === 'capture') {
    show($('page-capture'), true);
    resetCapture();
  } else if (h === 'upload') {
    show($('page-upload'), true);
    readUpload = overviewFields($('up-fields'));
  } else if (/^arm-\d+$/.test(h)) {
    show($('page-arm'), true);
    openArm(h);
  } else {
    app.arm = null;
    show($('page-catalog'), true);
    renderGrid();
  }
  window.scrollTo(0, 0);
}
window.addEventListener('hashchange', route);
setRole('student');
route();
