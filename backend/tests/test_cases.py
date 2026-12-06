import json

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
