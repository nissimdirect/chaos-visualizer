"""
Cymatics -- Glitch Overlay
Post-process effects: scanlines, chromatic aberration, vignette, flicker.
Applied after mode render, before upscale.
"""

import numpy as np
import pygame


def apply_scanlines(surface: pygame.Surface, intensity: float = 0.5):
    """Draw horizontal scanlines (CRT effect)."""
    w, h = surface.get_size()
    intensity = max(0.0, min(1.0, intensity))
    darken = int(intensity * 80)
    if darken < 1:
        return
    arr = pygame.surfarray.pixels3d(surface)
    # Darken every other row
    arr[:, 1::2, :] = np.clip(arr[:, 1::2, :].astype(np.int16) - darken, 0, 255).astype(np.uint8)
    del arr  # Release lock


def apply_chromatic_aberration(surface: pygame.Surface, offset: int = 2):
    """Shift R and B channels in opposite directions (RGB split)."""
    if offset < 1:
        return
    arr = pygame.surfarray.pixels3d(surface)
    w, h, _ = arr.shape
    # Shift red channel right, blue channel left
    new_r = np.zeros((w, h), dtype=np.uint8)
    new_b = np.zeros((w, h), dtype=np.uint8)
    new_r[offset:, :] = arr[:-offset, :, 0]
    new_b[:-offset, :] = arr[offset:, :, 2]
    arr[:, :, 0] = new_r
    arr[:, :, 2] = new_b
    del arr


def apply_vignette(surface: pygame.Surface, strength: float = 0.5):
    """Darken edges (CRT vignette)."""
    w, h = surface.get_size()
    strength = max(0.0, min(1.0, strength))
    if strength < 0.01:
        return
    # Create radial gradient mask
    cx, cy = w / 2, h / 2
    x = np.arange(w, dtype=np.float32).reshape(-1, 1)
    y = np.arange(h, dtype=np.float32).reshape(1, -1)
    dist = np.sqrt((x - cx) ** 2 + (y - cy) ** 2)
    max_dist = np.sqrt(cx ** 2 + cy ** 2)
    # Vignette: 1.0 at center, 0.0 at corners
    mask = 1.0 - (dist / max_dist) * strength
    mask = np.clip(mask, 0.0, 1.0)
    mask_3d = mask[:, :, np.newaxis]

    arr = pygame.surfarray.pixels3d(surface)
    arr[:] = np.clip(arr.astype(np.float32) * mask_3d, 0, 255).astype(np.uint8)
    del arr


def apply_flicker(surface: pygame.Surface, amount: float = 0.1, frame_count: int = 0):
    """Random brightness flicker (CRT power fluctuation)."""
    amount = max(0.0, min(0.3, amount))
    if amount < 0.01:
        return
    # Deterministic pseudo-random based on frame count
    rng = np.random.RandomState(frame_count % 10000)
    brightness_shift = rng.uniform(-amount, amount)
    shift = int(brightness_shift * 255)
    if shift == 0:
        return
    arr = pygame.surfarray.pixels3d(surface)
    arr[:] = np.clip(arr.astype(np.int16) + shift, 0, 255).astype(np.uint8)
    del arr
