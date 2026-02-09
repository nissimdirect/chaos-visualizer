"""
Cymatics -- Glitch Destroy
Beat-reactive glitch effects: row shift, block corrupt, color bleed.
These trigger on beats or when intensity is high enough.
"""

import numpy as np
import pygame


def apply_row_shift(surface: pygame.Surface, intensity: float = 0.5,
                    beat: bool = False, seed: int = 42):
    """Shift random rows horizontally (glitch displacement)."""
    if intensity < 0.05 and not beat:
        return
    w, h = surface.get_size()
    rng = np.random.RandomState(seed)

    # More rows shift on beat
    num_rows = int(h * intensity * (0.3 if beat else 0.1))
    if num_rows < 1:
        return

    arr = pygame.surfarray.pixels3d(surface)
    rows = rng.choice(h, size=min(num_rows, h), replace=False)
    for row in rows:
        shift = rng.randint(-int(w * intensity * 0.5), int(w * intensity * 0.5) + 1)
        if shift != 0:
            arr[:, row, :] = np.roll(arr[:, row, :], shift, axis=0)
    del arr


def apply_block_corrupt(surface: pygame.Surface, intensity: float = 0.5,
                        beat: bool = False, seed: int = 42):
    """Duplicate/scramble rectangular blocks of pixels."""
    if intensity < 0.1 and not beat:
        return
    w, h = surface.get_size()
    rng = np.random.RandomState(seed)

    num_blocks = int(intensity * (6 if beat else 2))
    if num_blocks < 1:
        return

    arr = pygame.surfarray.pixels3d(surface)
    for _ in range(num_blocks):
        bw = rng.randint(4, max(5, int(w * 0.3)))
        bh = rng.randint(2, max(3, int(h * 0.15)))
        src_x = rng.randint(0, max(1, w - bw))
        src_y = rng.randint(0, max(1, h - bh))
        dst_x = rng.randint(0, max(1, w - bw))
        dst_y = rng.randint(0, max(1, h - bh))
        arr[dst_x:dst_x + bw, dst_y:dst_y + bh, :] = arr[src_x:src_x + bw, src_y:src_y + bh, :]
    del arr


def apply_color_bleed(surface: pygame.Surface, intensity: float = 0.5,
                      beat: bool = False):
    """Bleed a single color channel horizontally (VHS tracking error)."""
    if intensity < 0.1 and not beat:
        return
    w, h = surface.get_size()
    arr = pygame.surfarray.pixels3d(surface)

    # Pick channel: 0=R on low intensity, 2=B on high
    channel = 0 if intensity < 0.5 else 2
    offset = int(intensity * 8) + (4 if beat else 0)
    if offset < 1:
        del arr
        return

    # Shift one channel
    shifted = np.roll(arr[:, :, channel], offset, axis=0)
    arr[:, :, channel] = shifted
    del arr
