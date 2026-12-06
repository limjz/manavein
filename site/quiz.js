// Case mode: cases are data (cases.json). A correct answer draws its highlight over the 3D arm.
// The arm is one textured mesh, so highlights are SVG drawn from invisible model-viewer hotspots that follow it.
const SVG = 'http://www.w3.org/2000/svg';
const COLORS = { grey: '#8b949a', green: '#1d9e55', red: '#d32f2f', yellow: '#e8a800', blue: '#2f6fd0', purple: '#7b3fb0' };
const VEINS = { mcv: 'median_cubital', cephalic: 'cephalic', basilic: 'basilic' };
const ILLUSTRATION = 'Illustration: approximate position, not from this scan.';
const $ = (id) => document.getElementById(id);

function svgEl(tag, attrs, text) {
  const e = document.createElementNS(SVG, tag);
  Object.entries(attrs).forEach(([k, v]) => e.setAttribute(k, v));
  if (text) e.textContent = text;
  return e;
}

function needle(angle, tipX, tipY, color, dashed) {
  const r = (angle * Math.PI) / 180;
  const line = svgEl('line', { x1: tipX - 120 * Math.cos(r), y1: tipY - 120 * Math.sin(r), x2: tipX, y2: tipY, stroke: color, 'stroke-width': 4 });
  if (dashed) line.setAttribute('stroke-dasharray', '6 5');
  return line;
}

// side view of skin and vein; schematic, not to scale
function diagram(kind) {
  const s = svgEl('svg', { viewBox: '0 0 300 170', role: 'img' });
  s.setAttribute('aria-label', kind === 'angle' ? 'Needle at 15 to 30 degrees, bevel up' : 'Needle too shallow, in the vein, or through it');
  s.append(
    svgEl('line', { x1: 0, y1: 70, x2: 300, y2: 70, stroke: '#c98d6b', 'stroke-width': 4 }),
    svgEl('rect', { x: 100, y: 95, width: 200, height: 34, rx: 17, fill: '#5b3a8e', 'fill-opacity': 0.3, stroke: '#5b3a8e' }),
    svgEl('text', { x: 292, y: 62, 'text-anchor': 'end' }, 'skin'),
    svgEl('text', { x: 292, y: 145, 'text-anchor': 'end' }, 'vein'),
  );
  if (kind === 'angle') {
    s.append(
      needle(22, 160, 112, '#2f6fd0'),
      svgEl('path', { d: 'M 6 70 A 50 50 0 0 0 10 51', fill: 'none', stroke: 'currentColor' }),
      svgEl('text', { x: 10, y: 20 }, '15–30°, bevel up'),
      svgEl('text', { x: 10, y: 162 }, 'Schematic, not to scale'),
    );
  } else {
    s.append(
      needle(22, 128, 86, '#d32f2f', true),
      needle(22, 175, 112, '#1d9e55'),
      needle(34, 215, 148, '#d32f2f', true),
      svgEl('text', { x: 10, y: 16 }, 'Green: tip in the lumen'),
      svgEl('text', { x: 10, y: 32 }, 'Red: too shallow, or through the vein'),
      svgEl('text', { x: 10, y: 162 }, 'Schematic, not to scale'),
    );
  }
  return s;
}

export function initQuiz({ mv, el, api, show, clearArm, frontView }) {
  const q = { arm: null, cases: null, i: 0, firstTry: 0, missed: false, shapes: [], points: [], frame: 0, seq: 0 };

  function sides() {
    const s = q.arm.arm_side;
    if (s !== 'left' && s !== 'right') return { side: 'affected', other: 'other' };
    return { side: s, other: s === 'left' ? 'right' : 'left' };
  }
  const fill = (t) => t.replace(/\{(side|other)\}/g, (_, k) => sides()[k]);

  function reset() {
    cancelAnimationFrame(q.frame);
    q.points.forEach((p) => p.remove());
    q.points = [];
    q.shapes = [];
    $('q-svg').replaceChildren();
    ['q-dim', 'q-cross', 'q-banner', 'q-diagram'].forEach((id) => show($(id), false));
    $('q-diagram').replaceChildren();
    $('q-legend').replaceChildren();
  }

  function anchor(at) {
    const p = el('i', 'qp');
    p.slot = 'hotspot-q-' + ++q.seq; // unique, so model-viewer never reuses an old position
    p.dataset.position = at.position.join(' ');
    p.dataset.normal = at.normal.join(' ');
    p.dataset.visibilityAttribute = 'visible';
    mv.append(p);
    q.points.push(p);
    return p;
  }

  function legend(color, text, dashed) {
    const li = el('li');
    if (color) {
      const key = el('i', dashed ? 'dashed' : null);
      key.style.borderTopColor = color;
      li.append(key);
    }
    li.append(el('span', color ? null : 'muted', text));
    $('q-legend').append(li);
  }

  function addLines(paths, h, dashed) {
    paths.forEach((path) => {
      const node = svgEl('polyline', { stroke: COLORS[h.color] });
      node.setAttribute('class', [dashed ? 'dashed' : '', h.style === 'pulse' ? 'pulse' : ''].join(' '));
      $('q-svg').append(node);
      q.shapes.push({ node, points: path.map(anchor), line: true });
    });
    legend(COLORS[h.color], h.label, dashed);
  }

  function addSpot(site, h, radius, mark) {
    const g = svgEl('g', {});
    const c = svgEl('circle', { r: radius, stroke: COLORS[h.color], fill: COLORS[h.color] });
    if (h.style === 'pulse') c.setAttribute('class', 'pulse');
    g.append(c);
    if (mark) g.append(svgEl('text', { fill: COLORS[h.color] }, mark));
    $('q-svg').append(g);
    q.shapes.push({ node: g, points: [anchor(site)], line: false });
    legend(COLORS[h.color], h.label);
  }

  // returns a reason when this arm lacks the data, so the gap is shown instead of a guess
  function apply(h) {
    const arm = q.arm;
    const knownSide = arm.arm_side === 'left' || arm.arm_side === 'right';
    const thumb = arm.arm_side === 'left' ? 'view_right' : 'view_left';
    const little = thumb === 'view_right' ? 'view_left' : 'view_right';
    const site = (k) => arm.sites.find((s) => s.key === k);
    const guide = (name, side) => {
      const path = knownSide && arm.guides && arm.guides[name][side];
      return path && path.length > 1 ? path : null;
    };
    const t = h.target;
    if (t in VEINS) {
      const paths = (arm.vein_segments || []).filter((s) => s.name === VEINS[t] && s.path).map((s) => s.path);
      if (paths.length) return addLines(paths, h, false);
      const drawn = t === 'mcv' && guide('mcv', thumb);
      if (drawn) {
        addLines([drawn], h, true);
        return legend(null, `No median cubital was identified on this arm. ${ILLUSTRATION}`);
      }
      return `${VEINS[t].replace('_', ' ')} vein: not identified on this arm, so it is not highlighted.`;
    }
    if (t === 'nerve' || t === 'artery') {
      const path = guide(t, little);
      if (!path) return `${h.label}: cannot be placed (needs the arm side and an elbow site).`;
      addLines([path], h, true);
      return legend(null, ILLUSTRATION);
    }
    if (t === 'puncture' || t === 'swelling') {
      const a = site('A') || site('B');
      if (!a) return `${h.label}: this arm has no elbow site.`;
      addSpot(a, h, t === 'swelling' ? 24 : 8);
      if (t === 'swelling') legend(null, ILLUSTRATION);
      return;
    }
    if (t === 'iv' || t === 'area') {
      const c = site('C');
      if (!c) return `${h.label}: this arm has no forearm site.`;
      addSpot(c, h, t === 'area' ? 34 : 16, '✗');
      return legend(null, ILLUSTRATION);
    }
    if (t === 'banner') {
      $('q-banner').textContent = fill(h.label);
      return show($('q-banner'), true);
    }
    if (t === 'cross' || t === 'dim') return show($('q-' + t), true);
    if (t === 'angle' || t === 'depth') {
      $('q-diagram').replaceChildren(diagram(t));
      return show($('q-diagram'), true);
    }
    return 'Unknown highlight in this case.';
  }

  // model-viewer moves the hotspots as it renders; copy their positions into the SVG each frame
  function draw() {
    const box = $('q-svg').getBoundingClientRect();
    const at = (p) => {
      const r = p.getBoundingClientRect();
      return p.hasAttribute('data-visible') ? [r.x - box.x, r.y - box.y] : null;
    };
    q.shapes.forEach(({ node, points, line }) => {
      const xy = points.map(at);
      if (line) {
        node.setAttribute('points', xy.filter(Boolean).map((p) => p.map((v) => v.toFixed(1)).join(',')).join(' '));
      } else {
        node.setAttribute('visibility', xy[0] ? 'visible' : 'hidden');
        if (xy[0]) node.setAttribute('transform', `translate(${xy[0][0]} ${xy[0][1]})`);
      }
    });
    q.frame = requestAnimationFrame(draw);
  }

  function setFb(cls, title, text) {
    const f = $('q-fb');
    f.className = 'fb ' + cls;
    f.replaceChildren();
    if (title) f.append(el('b', null, title), el('span', null, text));
  }

  function answer(c, n, button) {
    if (n !== c.correct) {
      q.missed = true;
      button.classList.add('wrong');
      button.disabled = true;
      setFb('bad', 'Not correct. ', 'Try again.');
      return;
    }
    if (!q.missed) q.firstTry++;
    $('q-options').querySelectorAll('button').forEach((b) => (b.disabled = true));
    button.classList.add('right');
    setFb('good', 'Correct. ', fill(c.explanation));
    const gaps = c.highlight.map(apply).filter(Boolean);
    gaps.forEach((g) => legend(null, g));
    frontView();
    if (q.shapes.length) draw();
    $('q-next').textContent = q.i + 1 < q.cases.length ? 'Next case' : 'See score';
    show($('q-next'), true);
    if (matchMedia('(max-width: 860px)').matches) mv.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  function showCase() {
    reset();
    clearArm();
    const c = q.cases[q.i];
    q.missed = false;
    $('q-step').textContent = `Case ${q.i + 1} of ${q.cases.length}`;
    $('q-question').textContent = fill(c.question);
    const box = $('q-options');
    box.replaceChildren();
    c.options.forEach((o, n) => {
      const b = el('button', 'btn', fill(o));
      b.type = 'button';
      b.addEventListener('click', () => answer(c, n, b));
      box.append(b);
    });
    setFb('', '', '');
    show($('q-next'), false);
  }

  function close() {
    reset();
    show($('q-body'), false);
    show($('q-start'), true);
    show($('q-intro'), false);
    $('q-step').textContent = '';
  }

  $('q-start').addEventListener('click', async () => {
    if (!q.arm) return;
    try {
      // fresh: lecturers may have edited them. Shared cases plus this arm's own.
      q.cases = (await api('cases.json')).filter((c) => !c.arm || c.arm === q.arm.id);
    } catch (e) {
      $('q-intro').textContent = e.message;
      show($('q-intro'), true);
      return;
    }
    q.i = 0;
    q.firstTry = 0;
    show($('q-body'), true);
    show($('q-start'), false);
    show($('q-intro'), false);
    showCase();
  });
  $('q-next').addEventListener('click', () => {
    if (q.i + 1 < q.cases.length) {
      q.i++;
      showCase();
      $('q-title').scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      return;
    }
    const score = `Finished: ${q.firstTry} of ${q.cases.length} right first time.`;
    close();
    $('q-intro').textContent = score;
    show($('q-intro'), true);
  });
  $('q-end').addEventListener('click', close);

  return {
    load(arm) {
      close();
      q.arm = arm;
    },
    close() {
      close();
      q.arm = null;
    },
  };
}
