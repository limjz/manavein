import json

from conftest import PASS

from backend.app import storage

TARGETS = {
    'mcv',
    'cephalic',
    'basilic',
    'nerve',
    'artery',
    'puncture',
    'swelling',
    'iv',
    'area',
    'cross',
    'banner',
    'dim',
    'depth',
    'angle',
}


def test_cases_are_well_formed(client):
    cases = client.get('/cases.json').json()
    assert [c['id'] for c in cases] == list(range(1, 11))
    for c in cases:
        assert c['question'] and c['explanation'] and 0 <= c['correct'] < len(c['options'])
        assert c['highlight'] and {h['target'] for h in c['highlight']} <= TARGETS


def old_meta(arm):
    """Turns a volume arm back into one seeded before veins were named, with a lecturer's edit."""
    path = storage.models_dir() / arm / 'meta.json'
    m = json.loads(path.read_text(encoding='utf-8'))
    for k in ('vein_segments', 'vessels', 'edges', 'guides'):
        m.pop(k, None)
    for s in m['sites']:
        s.pop('segment', None)
        s.pop('vessel', None)
    m.update(arm_side='unknown', title='Edited by lecturer')
    path.write_text(json.dumps(m), encoding='utf-8')
    return path


def test_backfill_adds_veins_and_keeps_edits(client):
    path = old_meta('arm-04')
    storage.backfill_from_repo()
    m = json.loads(path.read_text(encoding='utf-8'))
    assert (m['title'], m['arm_side']) == ('Edited by lecturer', 'left')
    assert m['guides'] and m['vein_segments'][0]['path'] and m['sites'][1]['vessel'] == 'basilic'


def test_backfill_skips_a_different_model(client):
    path = old_meta('arm-04')
    (path.parent / 'model.glb').write_bytes(b'glTF another arm that reused the id')
    storage.backfill_from_repo()
    assert 'guides' not in json.loads(path.read_text(encoding='utf-8'))


def test_backfill_leaves_deleted_arm_deleted(client):
    import shutil

    shutil.rmtree(storage.models_dir() / 'arm-04')
    storage.backfill_from_repo()
    assert not (storage.models_dir() / 'arm-04').exists()


NEW = {
    'question': 'Which vein is the first choice?',
    'options': ['Basilic', 'Median cubital'],
    'correct': 1,
    'explanation': 'Median cubital.',
}


def test_lecturer_adds_edits_deletes_case(client):
    r = client.post('/api/cases', json=NEW, headers=PASS)
    assert r.status_code == 201 and r.json()['id'] == 11
    assert client.get('/cases.json').json()[-1]['question'] == NEW['question']
    r = client.put('/api/cases/11', json={**NEW, 'question': 'Which vein first, then?'}, headers=PASS)
    assert r.status_code == 200 and client.get('/cases.json').json()[-1]['question'] == 'Which vein first, then?'
    assert client.delete('/api/cases/11', headers=PASS).status_code == 204
    assert len(client.get('/cases.json').json()) == 10


def test_edit_keeps_highlight(client):
    first = client.get('/cases.json').json()[0]
    body = {k: first[k] for k in ('question', 'options', 'correct', 'explanation', 'highlight')}
    assert client.put('/api/cases/1', json={**body, 'explanation': 'Edited.'}, headers=PASS).status_code == 200
    again = client.get('/cases.json').json()[0]
    assert again['explanation'] == 'Edited.' and again['highlight'] == first['highlight']


def test_students_cannot_change_cases(client):
    assert client.post('/api/cases', json=NEW).status_code == 401
    assert client.put('/api/cases/1', json=NEW).status_code == 401
    assert client.delete('/api/cases/1').status_code == 401
    assert client.post('/api/cases', json=NEW, headers={'X-Team-Passcode': 'wrong'}).status_code == 401
    assert len(client.get('/cases.json').json()) == 10


def test_bad_cases_refused(client):
    for bad in (
        {**NEW, 'correct': 2},
        {**NEW, 'options': ['Only one']},
        {**NEW, 'options': ['', 'x']},
        {**NEW, 'extra': 1},
        {**NEW, 'highlight': [{'target': 'script'}]},
    ):
        assert client.post('/api/cases', json=bad, headers=PASS).status_code == 422
    assert client.put('/api/cases/999', json=NEW, headers=PASS).status_code == 404


def test_case_can_belong_to_one_arm(client):
    r = client.post('/api/cases', json={**NEW, 'arm': 'arm-04'}, headers=PASS)
    assert r.status_code == 201 and client.get('/cases.json').json()[-1]['arm'] == 'arm-04'
    assert client.post('/api/cases', json={**NEW, 'arm': '../x'}, headers=PASS).status_code == 422
