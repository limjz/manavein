"""Regression check: importing samples/demo_arm.glb must reproduce the reference result (Arm 04).
Run: pipeline/.venv/Scripts/python pipeline/tests/test_import.py   (~1 min)"""

import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from manavein.importer import ROOT, import_glb, next_id


def test_demo_arm():
    with tempfile.TemporaryDirectory() as tmp:
        m = import_glb(ROOT / 'samples/demo_arm.glb', 'arm-04', site=Path(tmp) / 'site', private=Path(tmp) / 'private')
        assert m['segments'] == 15, m['segments']
        assert (m['status'], m['sample'], m['title'], m['desc'], m['notes']) == ('ready', False, '', '', '')
        assert m['coverage']['front'] == 'photo'
        assert [s['key'] for s in m['sites']] == list('ABCD') and m['missing_sites'] == []
        assert m['sites'][0]['position'] == [-0.0419, 0.2485, -0.0032]  # reference site A
        assert (m['elbow_y'], m['wrist_y']) == (0.4383, -0.198)
        assert 380 <= len(m['vein_points']) <= 480
        assert not any('consent' in k for k in m), 'consent details must stay out of the public meta.json'
        assert (Path(tmp) / 'private/arm-04/consent.json').exists()
        cat = json.loads((Path(tmp) / 'site/catalog.json').read_text())
        assert [a['id'] for a in cat['arms']] == ['arm-04']
        for f in ('model.glb', 'veinmap.jpg', 'thumb.jpg', 'meta.json'):
            assert (Path(tmp) / 'site/models/arm-04' / f).stat().st_size > 0


def test_demo_arm_veins_are_named():
    with tempfile.TemporaryDirectory() as tmp:
        m = import_glb(ROOT / 'samples/demo_arm.glb', 'arm-04', side='left', site=Path(tmp) / 'site', private=Path(tmp) / 'p')
        assert len(m['vein_segments']) == 15
        names = [v['name'] for v in m['vessels']]
        # strict position rules: no trace on this arm crosses the elbow with a median cubital's slant
        assert names == ['cephalic', 'basilic', 'median_antebrachial'], names
        assert {s['key']: s['vessel'] for s in m['sites']}['B'] == 'basilic'
        assert set(m['edges']) == {'view_left', 'view_right'}


def test_review_rule(monkeypatch):
    from manavein import trace

    real = trace.trace
    monkeypatch.setattr(trace, 'trace', lambda R: (real(R)[0], 3))  # pretend only 3 segments were found
    with tempfile.TemporaryDirectory() as tmp:
        m = import_glb(
            ROOT / 'samples/demo_arm.glb',
            'arm-09',
            site=Path(tmp) / 'site',
            private=Path(tmp) / 'private',
            sample=True,
            front_from_photo=False,
            consent_record={'captured_by': 'JZ'},
        )
        assert m['status'] == 'review' and m['sample'] is True and m['coverage']['front'] == 'generated'
        assert json.loads((Path(tmp) / 'private/arm-09/consent.json').read_text())['captured_by'] == 'JZ'


if __name__ == '__main__':
    test_demo_arm()
    print('ok')


def test_deleted_arm_id_is_never_reused(tmp_path):
    # a reused id serves a new model at an old URL; browsers and model-viewer then show the deleted arm
    models = tmp_path / 'models'
    (models / 'arm-01').mkdir(parents=True)
    newest = next_id(models)
    assert newest == 'arm-02'
    (models / newest).mkdir()
    shutil.rmtree(models / newest)  # lecturer deletes the newest arm
    assert next_id(models) == 'arm-03'
