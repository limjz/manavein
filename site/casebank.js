// Quiz cases at the bottom of an arm page: shared cases plus this arm's own. Everyone reads; lecturers add, edit, delete.
// User text always goes in with textContent.
export function initCaseBank({ api, el, show, $, isLecturer }) {
  let cases = [];
  let editing = null; // case being edited, or {} for a new one
  let armId = null;

  async function load(id = armId) {
    armId = id;
    $('cb-err').textContent = '';
    try {
      cases = (await api('cases.json')).filter((c) => !c.arm || c.arm === armId);
    } catch (e) {
      $('cb-err').textContent = e.message;
      cases = [];
    }
    render();
  }

  function render() {
    const lect = isLecturer();
    show($('cb-new'), lect && !editing);
    if (!lect) closeForm();
    const list = $('cb-list');
    list.replaceChildren();
    if (!cases.length) list.append(el('li', 'lockmsg', 'No cases yet.'));
    cases.forEach((c) => {
      const li = el('li', 'cb-item');
      // {side}/{other} are filled with the arm's side in the arm-page quiz; here no arm is chosen
      const plain = (x) => x.replace(/\{side\} /g, '').replace(/\{other\}/g, 'other');
      if (lect) li.append(el('p', 'cb-scope', c.arm ? 'This arm only' : 'All arms'));
      li.append(el('p', 'cb-q', plain(c.question)));
      const d = el('details');
      const ans = el('p', null);
      ans.append(el('b', null, plain(c.options[c.correct]) + '. '), document.createTextNode(plain(c.explanation)));
      d.append(el('summary', null, 'Show answer'), ans);
      li.append(d);
      if (lect) {
        const row = el('div', 'row');
        const ed = el('button', 'btn', 'Edit');
        ed.type = 'button';
        ed.addEventListener('click', () => openForm(c));
        const del = el('button', 'btn danger', 'Delete');
        del.type = 'button';
        del.addEventListener('click', () => remove(c, del));
        row.append(ed, del);
        li.append(row);
      }
      list.append(li);
    });
  }

  async function remove(c, btn) {
    if (btn.textContent !== 'Confirm delete') {
      btn.textContent = 'Confirm delete';
      return;
    }
    try {
      await api(`/api/cases/${c.id}`, { method: 'DELETE' });
      await load();
    } catch (e) {
      $('cb-err').textContent = e.message;
    }
  }

  function openForm(c) {
    editing = c;
    $('cb-form-title').textContent = c.id ? 'Edit case' : 'New case';
    $('cb-question').value = c.question || '';
    $('cb-explain').value = c.explanation || '';
    const box = $('cb-options');
    box.replaceChildren();
    const opts = c.options || [];
    for (let i = 0; i < Math.max(4, opts.length); i++) {
      const row = el('div', 'cb-opt');
      const r = el('input');
      r.type = 'radio';
      r.name = 'cb-correct';
      r.value = String(i);
      r.checked = c.correct === i;
      r.setAttribute('aria-label', `Option ${i + 1} is the correct answer`);
      const t = el('input');
      t.type = 'text';
      t.maxLength = 300;
      t.value = opts[i] || '';
      t.setAttribute('aria-label', `Option ${i + 1}`);
      row.append(r, t);
      box.append(row);
    }
    $('cb-form-err').textContent = '';
    show($('cb-form'), true);
    show($('cb-new'), false);
    $('cb-question').focus();
  }

  function closeForm() {
    editing = null;
    show($('cb-form'), false);
  }

  $('cb-new').addEventListener('click', () => openForm({}));
  $('cb-cancel').addEventListener('click', () => {
    closeForm();
    render();
  });
  $('cb-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const rows = [...document.querySelectorAll('#cb-options .cb-opt')];
    const filled = rows.filter((r) => r.children[1].value.trim());
    const pick = rows.find((r) => r.children[0].checked);
    const err = !$('cb-question').value.trim()
      ? 'Write the question.'
      : filled.length < 2
        ? 'Give at least two answer options.'
        : !pick || !pick.children[1].value.trim()
          ? 'Choose which filled option is correct.'
          : !$('cb-explain').value.trim()
            ? 'Write the explanation students see after answering.'
            : '';
    $('cb-form-err').textContent = err;
    if (err) return;
    const body = {
      question: $('cb-question').value.trim(),
      options: filled.map((r) => r.children[1].value.trim()),
      correct: filled.indexOf(pick),
      explanation: $('cb-explain').value.trim(),
      highlight: editing.highlight || [], // 3D highlights are kept as they were; new cases have none
      ...(editing.id ? (editing.arm ? { arm: editing.arm } : {}) : { arm: armId }),
    };
    try {
      await api(editing.id ? `/api/cases/${editing.id}` : '/api/cases', {
        method: editing.id ? 'PUT' : 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      closeForm();
      await load();
    } catch (e2) {
      $('cb-form-err').textContent = e2.message;
    }
  });

  return { load, render };
}
