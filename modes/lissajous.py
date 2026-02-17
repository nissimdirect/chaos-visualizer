"""
Chaos Visualizer -- Lissajous Pure Mode
Dedicated XY Lissajous figures driven by audio frequency bands.
Bass drives X frequency, mids drive Y frequency, creating evolving
geometric patterns. Phosphor trail with slow decay.
"""

import math
import numpy as np
import pygame
from core.param_descriptor import ParamDescriptor


class LissajousMode:
    """Pure Lissajous XY mode with audio-reactive frequency ratios."""

    PHOSPHOR_DECAY = 0.95     # Slower decay = longer trails
    RESOLUTION = 1024         # Points per frame
    LINE_THICKNESS = 2        # Thicker beam

    # Simple integer ratios produce clean figures
    RATIOS = [
        (1, 1), (1, 2), (2, 3), (3, 4), (3, 2),
        (4, 3), (5, 4), (5, 6), (2, 1), (3, 1),
    ]

    PARAMS = {
        "phosphor_decay": ParamDescriptor("phosphor_decay", "Trail Length", 0.85, 0.99, 0.95, 0.01),
        "trail_length": ParamDescriptor("trail_length", "Resolution", 256, 2048, 1024, 128, "int"),
        "line_thickness": ParamDescriptor("line_thickness", "Thickness", 1, 4, 2, 1, "int"),
    }

    def __init__(self):
        self.params = {k: v.default for k, v in self.PARAMS.items()}
        self._decay_surface = None
        self._ratio_idx = 0
        self._phase = 0.0
        self._phase_offset = 0.0
        self._beat_count = 0
        self._t = np.linspace(0, 2 * np.pi, self.RESOLUTION, dtype=np.float32)

    def render(self, surface: pygame.Surface, audio, palette):
        """Render Lissajous figure."""
        w, h = surface.get_size()

        # Initialize / resize decay surface
        if self._decay_surface is None or self._decay_surface.get_size() != (w, h):
            self._decay_surface = pygame.Surface((w, h))
            self._decay_surface.fill(palette.background)

        phosphor_decay = self.params.get("phosphor_decay", self.PHOSPHOR_DECAY)
        line_thickness = int(self.params.get("line_thickness", self.LINE_THICKNESS))

        # Phosphor decay
        decay_array = pygame.surfarray.pixels3d(self._decay_surface)
        bg = np.array(palette.background, dtype=np.float32)
        arr = decay_array.astype(np.float32)
        arr = arr * phosphor_decay + bg * (1 - phosphor_decay)
        decay_array[:] = np.clip(arr, 0, 255).astype(np.uint8)
        del decay_array

        # Audio parameters
        bands = audio.bands if hasattr(audio, 'bands') and audio.bands is not None else np.zeros(7)
        bass = float(np.mean(bands[:2])) if len(bands) >= 2 else 0.0
        mids = float(np.mean(bands[2:5])) if len(bands) >= 5 else 0.0
        highs = float(np.mean(bands[5:])) if len(bands) > 5 else 0.0
        amp = float(audio.amplitude_smooth) if hasattr(audio, 'amplitude_smooth') else 0.0

        # Beat changes ratio
        if hasattr(audio, 'beat') and audio.beat:
            self._beat_count += 1
            if self._beat_count % 4 == 0:  # Every 4th beat
                self._ratio_idx = (self._ratio_idx + 1) % len(self.RATIOS)

        ratio_a, ratio_b = self.RATIOS[self._ratio_idx]

        # Phase advances with mids, creating rotation
        self._phase += 0.02 + mids * 0.08
        # Phase offset from highs (creates figure wobble)
        self._phase_offset = highs * math.pi * 0.5

        # Build Lissajous curve
        # x = sin(a*t + phase), y = sin(b*t + phase_offset)
        freq_a = ratio_a + bass * 0.3  # Bass slightly detunes X
        freq_b = ratio_b + mids * 0.2  # Mids slightly detune Y

        x_signal = np.sin(freq_a * self._t + self._phase)
        y_signal = np.sin(freq_b * self._t + self._phase_offset)

        # Scale: amplitude drives size
        cx, cy = w / 2, h / 2
        scale = min(w, h) * 0.38 * (0.5 + amp * 2.0)
        scale = min(scale, min(w, h) * 0.45)  # Cap at 90% of screen

        # Convert to pixel coordinates
        px = (cx + x_signal * scale).astype(np.int32)
        py = (cy + y_signal * scale).astype(np.int32)
        px = np.clip(px, 0, w - 1)
        py = np.clip(py, 0, h - 1)

        # Draw the figure
        points = list(zip(px.tolist(), py.tolist()))
        if len(points) > 1:
            # Color varies along the curve
            n_segments = 8
            seg_len = len(points) // n_segments
            for seg in range(n_segments):
                start = seg * seg_len
                end = start + seg_len + 1
                if end > len(points):
                    end = len(points)
                seg_points = points[start:end]
                if len(seg_points) < 2:
                    continue
                t = seg / n_segments
                color = palette.color_at(t)
                brightness = min(1.0, amp * 6.0 + 0.4)
                draw_color = tuple(int(c * brightness) for c in color)
                pygame.draw.lines(self._decay_surface, draw_color, False,
                                  seg_points, line_thickness)

        # Center dot (always visible)
        pygame.draw.circle(self._decay_surface, palette.accent,
                           (int(cx), int(cy)), 2)

        # Blit to output
        surface.blit(self._decay_surface, (0, 0))

        # Beat flash
        if hasattr(audio, 'beat') and audio.beat:
            flash = pygame.Surface((w, h), pygame.SRCALPHA)
            flash.fill((*palette.accent, 15))
            surface.blit(flash, (0, 0))
