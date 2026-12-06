import numpy as np
from manavein import trace
from manavein.importer import apply_names, name_segment


def seg(off, band, angle=0, id=1, length=100):
    return {'id': id, 'off': off, 'band': band, 'angle': angle, 'length': length, 'anchor': [0, 0, 0], 'normal': [0, 0, 1]}


def test_side_veins_follow_arm_side():
    assert (name_segment(seg(0.6, 0.5), 'left'), name_segment(seg(0.6, 0.5), 'right')) == ('cephalic', 'basilic')
    assert (name_segment(seg(-0.6, 0.5), 'left'), name_segment(seg(-0.6, 0.5), 'right')) == ('basilic', 'cephalic')
    assert name_segment(seg(0.6, 0.5), 'unknown') is None


def test_median_cubital_needs_the_right_slant():
    assert name_segment(seg(0.0, 0.2, angle=35), 'left') == 'median_cubital'
    assert name_segment(seg(0.0, 0.2, angle=-35), 'right') == 'median_cubital'
    assert name_segment(seg(0.0, 0.2, angle=-35), 'left') is None
    assert name_segment(seg(0.0, 0.2, angle=35), 'unknown') is None


def test_middle_and_wrist():
    assert name_segment(seg(0.0, 0.5), 'left') == 'median_antebrachial'
    assert name_segment(seg(0.6, 0.95), 'left') is None


def test_pieces_are_grouped_into_one_vessel():
    meta = {
        'arm_side': 'left',
        'vein_segments': [seg(-0.6, 0.4, id=1, length=50), seg(-0.5, 0.7, id=2, length=200)],
        'sites': [{'key': 'B', 'segment': 1}],
    }
    apply_names(meta)
    assert [(v['name'], v['segments']) for v in meta['vessels']] == [('basilic', 2)]
    assert (meta['sites'][0]['vessel'], meta['sites'][0]['verdict']) == ('basilic', 'last choice')


def test_segment_features_on_synthetic_cylinder():
    N = 200
    mask = np.zeros((N, N), bool)
    mask[:, 50:150] = True
    R = {'mask': mask, 'z': np.zeros((N, N)), 'n': np.dstack([np.zeros((N, N))] * 2 + [np.ones((N, N))]), 'N': N}
    R.update(span=1.0, cx=0.0, cy=0.0)
    lb = np.zeros((N, N), int)
    for y in range(40, 80):
        lb[y, 100 + (y - 40)] = 1  # runs down towards the viewer's right at 45 degrees
    (s,) = trace.vein_segments(R, lb, top=0, wrist=200)
    assert s['angle'] == 45 and s['off'] > 0 and s['band'] == 0.3
    edges = trace.arm_edges(R, 0, 200)
    assert edges['view_left']['position'][0] < 0 < edges['view_right']['position'][0]


def test_paths_and_guides_on_synthetic_cylinder():
    N = 200
    mask = np.zeros((N, N), bool)
    mask[:, 50:150] = True
    R = {'mask': mask, 'z': np.zeros((N, N)), 'n': np.dstack([np.zeros((N, N))] * 2 + [np.ones((N, N))]), 'N': N}
    R.update(span=1.0, cx=0.0, cy=0.0)
    lb = np.zeros((N, N), int)
    lb[20:120, 80] = 1
    lb[60:120, 130] = 1  # a fork: the path keeps to one branch
    path = trace.vein_segments(R, lb, 0, 200)[0]['path']
    assert 2 <= len(path) <= 14 and len({p['position'][0] for p in path}) == 1
    ys = [p['position'][1] for p in path]
    assert ys == sorted(ys, reverse=True)
    g = trace.arm_guides(R, 60, 150)
    assert g['nerve']['view_left'][0]['position'][0] < g['artery']['view_left'][0]['position'][0] < 0
    mcv = g['mcv']['view_right']  # thumb side on the right: the lower end is on the right
    assert mcv[-1]['position'][0] > 0 > mcv[0]['position'][0]
