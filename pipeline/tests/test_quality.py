import numpy as np
from manavein import quality
from manavein.cutout import cutout_array
from synth import ELBOW, FIST, arm_photo


def check(img, elbow=ELBOW, fist=FIST):
    _, mask, _ = cutout_array(img, elbow, fist)
    return quality.check(img, mask)


def test_good_photo_passes():
    q = check(arm_photo())
    assert q['passed'], q
    assert q['scores']['vein_signal'] >= 25


def test_blurry_fails():
    assert 'Hold still' in check(arm_photo(blur=8))['reasons']


def test_small_arm_fails():
    assert 'Move closer' in check(arm_photo(scale=0.4), (0.5, 0.42), (0.5, 0.58))['reasons']


def test_overexposed_fails():
    assert 'Too bright / too dark' in check(arm_photo(veins=False, value=(255, 255, 255)))['reasons']


def test_flat_arm_low_vein_signal():
    flat, veined = check(arm_photo(veins=False)), check(arm_photo())
    assert flat['scores']['vein_signal'] < 25 <= veined['scores']['vein_signal']
    assert any(r.startswith('No visible veins') for r in flat['reasons'])


def test_light_background_not_refused():
    # owner photo: white desk and beige wall looked 'skin-coloured' at the photo edges and blocked a good arm
    img = arm_photo()
    img[(img == (55, 50, 48)).all(axis=2)] = (118, 148, 200)
    q = quality.check(img, _ellipse_mask(img))
    assert 'Use a plain cloth' not in q['reasons']


def test_tap_off_arm_raises():
    img = arm_photo()
    try:
        cutout_array(img, (0.02, 0.02), (0.05, 0.05))
    except ValueError as e:
        assert 'arm not found' in str(e)
    else:
        raise AssertionError('expected ValueError')


def _ellipse_mask(img):
    import cv2

    h, w = img.shape[:2]
    m = np.zeros((h, w), np.uint8)
    cv2.ellipse(m, (w // 2, h // 2), (int(0.18 * w), int(0.46 * h)), 0, 0, 360, 1, -1)
    return m.astype(bool)
