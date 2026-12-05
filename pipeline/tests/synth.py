"""Synthetic arm photos for tests: skin-coloured forearm on dark cloth, optional dark vein lines."""

import cv2
import numpy as np

ELBOW, FIST = (0.5, 0.2), (0.5, 0.85)


def arm_photo(w=1200, h=900, veins=True, blur=0.0, scale=1.0, seed=0, value=None):
    rng = np.random.default_rng(seed)
    img = np.full((h, w, 3), (55, 50, 48), np.uint8)  # dark grey-blue cloth
    cx, cy = w // 2, h // 2
    axes = (int(0.18 * w * scale), int(0.46 * h * scale))
    cv2.ellipse(img, (cx, cy), axes, 0, 0, 360, value or (120, 150, 205), -1)  # BGR skin
    arm = np.zeros((h, w), np.uint8)
    cv2.ellipse(arm, (cx, cy), axes, 0, 0, 360, 255, -1)
    if veins:
        for i in range(6):
            x0 = cx + int((i - 2.5) * axes[0] * 0.25)
            pts = np.array([[x0 + int(12 * np.sin(t / 40 + i)), t] for t in range(cy - axes[1] // 2, cy + axes[1] // 2, 4)])
            cv2.polylines(img, [pts.astype(np.int32)], False, (95, 105, 140), 9)
    noise = rng.normal(0, 4, img.shape)
    img = np.clip(img + noise * (arm[..., None] > 0), 0, 255).astype(np.uint8)
    if blur:
        img = cv2.GaussianBlur(img, (0, 0), blur)
    return img
