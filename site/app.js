// ManaVein page logic. Routes: #catalog, #<arm-id>, #capture, #upload (last two: Lecturer mode).
// User text always goes in with textContent. Every fetch goes through api(), which turns failures into messages.
import { initQuiz } from './quiz.js';
import { initCaseBank } from './casebank.js';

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
  const changed = app.role !== r;
  app.role = r;
  if (r === 'student') sessionStorage.removeItem(PASS_KEY);
  $('r-stu').setAttribute('aria-pressed', String(r === 'student'));
  $('r-lec').setAttribute('aria-pressed', String(r === 'lecturer'));
  document.querySelectorAll('.lect').forEach((x) => show(x, r === 'lecturer'));
  document.querySelectorAll('.stu').forEach((x) => show(x, r === 'student')); // lecturers edit cases below instead
  if (r === 'lecturer') quiz.close();
  const h = location.hash;
  if (r === 'student' && (h === '#capture' || h === '#upload')) location.hash = '#catalog';
  else if (app.arm) renderArm(app.arm);
  if (changed && (h === '' || h === '#catalog')) renderGrid(); // lecturers also see arms needing review
  caseBank.render();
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
function overviewFields(box, v = {}, needSide = false) {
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
  const side = needSide
    ? select(p + 'side', 'Arm side *', { '': 'Choose…', left: SIDE.left, right: SIDE.right }, '')
    : select(p + 'side', 'Arm side', SIDE, v.arm_side || 'unknown');
  if (needSide) {
    side.querySelector('select').setAttribute('aria-required', 'true');
    const err = el('div', 'err');
    err.id = p + 'side-err';
    side.append(err);
  }
  two.append(side, select(p + 'diff', 'Difficulty', DIFF, v.difficulty || 'unrated'));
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

function sideChosen(box) {
  const ok = $(box + '-side').value !== '';
  $(box + '-side-err').textContent = ok ? '' : 'Choose the left or right arm.';
  return ok;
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
    if (a.arm_side in { left: 1, right: 1 }) m.append(el('small', null, SIDE[a.arm_side] + ' arm'));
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
  show($('s-sites'), on);
}
let markSeq = 0;
function addMark(cls, text, at) {
  const m = el('div', 'mark ' + cls, text);
  m.slot = 'hotspot-mark-' + ++markSeq; // unique, so model-viewer never reuses an old position
  m.dataset.position = at.position.join(' ');
  m.dataset.normal = at.normal.join(' ');
  m.dataset.visibilityAttribute = 'visible';
  mv.append(m);
  return m;
}
function renderMarks(m) {
  mv.querySelectorAll('.mark').forEach((x) => x.remove());
  const known = m.arm_side === 'left' || m.arm_side === 'right';
  // inner arm facing the viewer, elbow up: a left arm has its thumb side on the viewer's right
  const thumb = m.arm_side === 'left' ? 'view_right' : 'view_left';
  if (known && m.edges) {
    const little = thumb === 'view_right' ? 'view_left' : 'view_right';
    const out = (edge) => (edge === 'view_right' ? 'to-right' : 'to-left');
    addMark('side ' + out(thumb), 'Thumb side', m.edges[thumb]);
    addMark('side ' + out(little), 'Little-finger side', m.edges[little]);
    // orientation hint only: fade out so it doesn't sit on the arm
    clearTimeout(app.sideTimer);
    app.sideTimer = setTimeout(() => mv.querySelectorAll('.mark.side').forEach((x) => x.classList.add('gone')), 10000);
  }
  const toThumb = thumb === 'view_right' ? 'to-right' : 'to-left';
  const toLittle = thumb === 'view_right' ? 'to-left' : 'to-right';
  const lean = { median_cubital: 'to-up', cephalic: toThumb, basilic: toLittle, median_antebrachial: 'to-down' };
  (m.vessels || []).forEach((v) => show(addMark('vein ' + lean[v.name], v.label, { position: v.anchor, normal: v.normal }), app.veinOn));
  const list = $('s-veins');
  list.replaceChildren();
  if (!m.vein_segments) {
    list.append(el('p', 'lockmsg', 'This arm was imported before veins were named.'));
    return;
  }
  Object.entries(VEIN_NOTE).forEach(([name, note]) => {
    const v = m.vessels.find((x) => x.name === name);
    const r = el('div', 'site');
    r.append(el('span', null, v ? note : `${note.split(':')[0]}: not identified on this arm.`));
    if (!v) r.classList.add('muted');
    list.append(r);
  });
  list.append(el('p', 'lockmsg', 'Names are estimated from position; confirm by palpation. Unclear traces stay unnamed.'));
}
async function setVeins(on) {
  try {
    const slot = mv.model.materials[0].pbrMetallicRoughness.baseColorTexture;
    if (!app.origTex) app.origTex = slot.texture;
    if (on && !app.veinTex) app.veinTex = await mv.createTexture(`models/${app.arm.id}/${app.arm.veinmap}`);
    slot.setTexture(on ? app.veinTex : app.origTex);
    app.veinOn = on;
    mv.querySelectorAll('.mark.vein').forEach((x) => show(x, on));
    show($('vein-key'), on);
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
  const VERDICT = { good: ['v-good', 'Good first choice'], acceptable: ['v-ok', 'Acceptable'], possible: ['v-ok', 'Possible, veins roll'], 'last choice': ['v-avoid', 'Last choice'], avoid: ['v-avoid', 'Avoid'] };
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
  renderMarks(m);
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
  app.veinOn = false;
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
  quiz.load(m);
  caseBank.load(m.id);
  markNoData();
  if (app.lesson) {
    app.lesson = false;
    setFb('warn', 'Lesson 1: find the median cubital vein. ', 'Turn on the vein map and find the vein labelled "Median cubital" crossing the inner elbow. Then place the needle on it.');
  }
}

// Lesson 1 needs an arm where a median cubital vein was traced.
$('lesson-1').addEventListener('click', async () => {
  $('lesson-err').textContent = '';
  try {
    const { arms } = await api('catalog.json');
    for (const a of arms) {
      const m = await api(`models/${a.id}/meta.json`);
      if ((m.vessels || []).some((v) => v.name === 'median_cubital')) {
        app.lesson = true;
        location.hash = '#' + a.id;
        return;
      }
    }
    $('lesson-err').textContent = 'No arm in the catalog has a traced median cubital vein yet.';
  } catch (e) {
    $('lesson-err').textContent = e.message;
  }
});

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

// Scrolling the page over the viewer must scroll, not zoom: only Ctrl+wheel reaches model-viewer.
// Capture phase on the host runs before model-viewer's own listener inside its shadow DOM.
mv.addEventListener('wheel', (e) => { if (!e.ctrlKey) e.stopPropagation(); }, { capture: true });
function zoom(f) {
  const o = mv.getCameraOrbit();
  mv.cameraOrbit = `${o.theta}rad ${o.phi}rad ${o.radius * f}m`;
}
$('z-in').addEventListener('click', () => zoom(0.8));
$('z-out').addEventListener('click', () => zoom(1.25));

// Only the front came from the photo: grey the model and say so when another side faces the viewer.
function markNoData() {
  if (!app.arm) return;
  const fromPhoto = app.arm.coverage && app.arm.coverage.front === 'photo';
  const deg = Math.abs((((mv.getCameraOrbit().theta * 180) / Math.PI + 540) % 360) - 180);
  mv.parentElement.classList.toggle('nodata', !fromPhoto || deg > 75);
}
mv.addEventListener('camera-change', markNoData);
$('b-sites').addEventListener('click', () => showSites($('b-sites').getAttribute('aria-pressed') !== 'true'));
// Needle mode stays on until "Remove needle": each tap moves the pin and gives new feedback.
function setNeedle(on) {
  app.placing = on;
  $('b-pin').setAttribute('aria-pressed', String(on));
  $('b-pin').textContent = on ? 'Remove needle' : 'Place needle';
  $('hint').textContent = 'Tap the arm where the needle goes in.';
  show($('hint'), on);
  if (!on) clearPin();
}
$('b-pin').addEventListener('click', () => setNeedle(!app.placing));
function clearPin() {
  if (app.pin) app.pin.remove();
  app.pin = null;
  setFb();
}
// a drag to rotate the arm also ends in a click: only a still tap places the needle
let downAt = null;
mv.addEventListener('pointerdown', (e) => (downAt = [e.clientX, e.clientY]));
const VEIN_NOTE = {
  median_cubital: 'Median cubital vein: crosses the roof of the cubital fossa, joining the cephalic and basilic veins. First choice.',
  cephalic: 'Cephalic vein: lateral (thumb) side. Second choice.',
  basilic: 'Basilic vein: medial (little-finger) side. Last choice.',
  median_antebrachial: 'Median antebrachial vein: runs down the middle of the forearm (present in some people).',
};
const FOREARM_TEXT =
  "Forearm veins are an acceptable alternative when antecubital veins aren't suitable. Usually smaller: anchor firmly, expect more discomfort.";
const WRIST_TEXT =
  'Avoid the palmar (inner) wrist: median nerve, tendons and radial artery lie close to the surface. The cephalic vein near the lateral wrist is linked with superficial radial nerve injury.';
const ELBOW_FB = {
  median_cubital: ['good', 'median cubital, first choice. ', 'Crosses the elbow and is usually well anchored. Confirm by palpation.'],
  cephalic: ['warn', 'cephalic vein: acceptable second choice. ', 'Confirm by palpation.'],
  basilic: [
    'bad',
    'basilic vein: last choice. ',
    "Lies close to the brachial artery and median nerve; tends to roll. Use only if median cubital and cephalic aren't suitable.",
  ],
};
function siteFeedback(key) {
  if (key === 'C') return ['warn', 'C: forearm. ', FOREARM_TEXT];
  if (key === 'D') return ['bad', 'D: avoid. ', WRIST_TEXT];
  const site = app.arm.sites.find((x) => x.key === key);
  const fb = ELBOW_FB[site && site.vessel];
  return fb ? [fb[0], `${key}: ${fb[1]}`, fb[2]] : ['warn', `${key}: inner elbow, vein not named. `, 'Identify the vein by palpation first.'];
}
document.querySelectorAll('.hs').forEach((h) =>
  h.addEventListener('click', (e) => {
    e.stopPropagation();
    const key = h.slot.replace('hotspot-', '');
    if (app.arm && /^[A-D]$/.test(key)) setFb(...siteFeedback(key));
  }),
);
mv.addEventListener('click', (e) => {
  if (!app.placing || !app.arm) return;
  if (downAt && Math.hypot(e.clientX - downAt[0], e.clientY - downAt[1]) > 6) return;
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
  const a = app.arm;
  const p = hit.position;
  const L = a.elbow_y - a.wrist_y;
  const t = (a.elbow_y - p.y) / L;
  let best = 1e9;
  (a.vein_points || []).forEach((v) => {
    best = Math.min(best, Math.hypot(v[0] - p.x, v[1] - p.y, v[2] - p.z));
  });
  // no millimetres: the model scale is not calibrated, so only three coarse results
  const hitVein =
    best < 0.025 * L
      ? ['good', 'On the vein ✓']
      : best < 0.06 * L
        ? ['warn', 'Close, move toward the vein (!)']
        : ['bad', 'Missed ✗'];
  let zone;
  if (t < 0) zone = ['bad', 'Above the elbow line. Too close to the tourniquet: move down to the inner elbow.'];
  else if (t < 0.35) zone = ['good', 'Inner elbow: a standard site. Confirm the vein by palpation before inserting.'];
  else if (t < 0.65) zone = ['warn', FOREARM_TEXT];
  else zone = ['bad', WRIST_TEXT];
  const rank = ['good', 'warn', 'bad'];
  const cls = rank[Math.max(rank.indexOf(hitVein[0]), rank.indexOf(zone[0]))];
  setFb(cls, hitVein[1] + ' ', zone[1]);
});

// ---------- case quiz ----------
const quiz = initQuiz({
  mv,
  el,
  api,
  show,
  // before every case: nothing on the arm may give the answer away
  clearArm() {
    if (app.veinOn) setVeins(false);
    showSites(false);
    setNeedle(false);
  },
  frontView: () => $('b-front').click(),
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

const caseBank = initCaseBank({ api, el, show, $, isLecturer: () => app.role === 'lecturer' });

// ---------- tourniquet timer ----------
const TQ_ON_S = 60;
const TQ_WAIT_S = 120;
const tq = { phase: 'off', end: 0, timer: null };
function tqSet(phase, msg) {
  tq.phase = phase;
  tq.end = Date.now() + (phase === 'on' ? TQ_ON_S : TQ_WAIT_S) * 1000;
  $('tq-msg').textContent = msg;
  $('tq').classList.toggle('release', phase === 'wait');
  show($('tq'), true);
  show($('tq-again'), false);
  if (!tq.timer) tq.timer = setInterval(tqTick, 250);
  tqTick();
}
function tqStart() {
  if (tq.phase === 'off' || tq.phase === 'ready') tqSet('on', 'Tourniquet on: take the photo now.');
}
function tqRelease(why) {
  if (tq.phase === 'on') tqSet('wait', `${why} Release the tourniquet now. Wait about 2 minutes before reapplying.`);
}
function tqTick() {
  const left = Math.max(0, Math.ceil((tq.end - Date.now()) / 1000));
  $('tq-time').textContent = `${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')}`;
  if (left) return;
  if (tq.phase === 'on') {
    tqRelease('Time is up.');
    return;
  }
  clearInterval(tq.timer);
  tq.timer = null;
  tq.phase = 'ready';
  $('tq-msg').textContent = 'The tourniquet may be reapplied if you need another photo.';
  $('tq').classList.remove('release');
  show($('tq-again'), true);
}
$('tq-again').addEventListener('click', tqStart);
$('tq-close').addEventListener('click', () => {
  clearInterval(tq.timer);
  tq.timer = null;
  tq.phase = 'off';
  show($('tq'), false);
});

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
  if (all) {
    tqStart();
    step(3);
  }
});

function onPhoto(f) {
  if (!f) return;
  if (f.size > 15 * 1024 * 1024) {
    $('ph-err').textContent = 'The photo is larger than 15 MB.';
    return;
  }
  $('ph-err').textContent = '';
  tqRelease('Photo taken.');
  cap.file = f;
  cap.taps = [];
  drawTaps();
  const img = $('tap-img');
  img.onerror = () => {
    // Some browsers cannot preview HEIC; the server can still read it, but taps need a preview.
    $('ph-err').textContent = 'This browser cannot show the photo. Take it again as JPEG (camera setting "Most compatible").';
    step(3);
  };
  // The wrapper must be exactly the photo's size, or the % positioned tap dots drift off the photo.
  img.onload = () => $('tapwrap').style.setProperty('--ar', img.naturalWidth / img.naturalHeight);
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
      ? [document.createTextNode('Tap the '), el('b', null, 'inner elbow'), document.createTextNode(', just below the tourniquet.')]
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
    cap.readOverview = overviewFields($('cap-fields'), {}, true);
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
  if (!sideChosen('cap-fields')) return;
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
  if (!sideChosen('up-fields')) return;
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
  if (h !== 'capture') tqRelease('You left the capture page.');
  setNeedle(false);
  showSites(false);
  closeEdit();
  quiz.close();
  if ((h === 'capture' || h === 'upload') && app.role !== 'lecturer') {
    location.hash = '#catalog';
    return;
  }
  if (h === 'capture') {
    show($('page-capture'), true);
    resetCapture();
  } else if (h === 'upload') {
    show($('page-upload'), true);
    readUpload = overviewFields($('up-fields'), {}, true);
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
