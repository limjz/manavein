import numpy as np
from manavein import quality


def _frame(fraction: float):
    """Noisy photo with a rectangular 'arm' covering `fraction` of the frame."""
    rng = np.random.default_rng(0)
    bgr = rng.integers(60, 200, (600, 800, 3), dtype=np.uint8)
    mask = np.zeros((600, 800), bool)
    h = int(600 * 0.8)
    mask[60 : 60 + h, 100 : 100 + int(fraction * 600 * 800 / h)] = True
    return bgr, mask


def test_whole_forearm_in_frame_is_big_enough():
    # elbow-to-fist in one 4:3 shot covers about 10-20% of the frame (probe on the example photo)
    assert 'Move closer' not in quality.check(*_frame(0.12))['reasons']


def test_arm_across_portrait_photo_is_big_enough():
    # owner photo: forearm across a portrait shot covered 7.2% of the frame, vein signal 13x the gate
    assert 'Move closer' not in quality.check(*_frame(0.065))['reasons']


def test_tiny_arm_still_rejected():
    assert 'Move closer' in quality.check(*_frame(0.04))['reasons']
