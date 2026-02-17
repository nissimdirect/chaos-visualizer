"""
Cymatics -- Waveform Mode
Pioneer CDJ-style horizontal scrolling waveform, frequency-colored.
Blue/purple = bass, green/yellow = mids, red/white = highs.
"""

import numpy as np
import pygame
from core.param_descriptor import ParamDescriptor


class WaveformMode:
    """Horizontal scrolling waveform a la Pioneer CDJ, colored by frequency content."""

    SCROLL_SPEED = 2  # Pixels per frame

    PARAMS = {
        "scroll_speed": ParamDescriptor("scroll_speed", "Scroll Speed", 1, 8, 2, 1, "int"),
        "line_thickness": ParamDescriptor("line_thickness", "Thickness", 1, 4, 1, 1, "int"),
    }

    def __init__(self):
        self.params = {k: v.default for k, v in self.PARAMS.items()}
        self._history = None  # Will be initialized on first render
        self._color_history = None

    def render(self, surface: pygame.Surface, audio, palette):
        """Render scrolling waveform onto surface."""
        w, h = surface.get_size()
        surface.fill(palette.background)

        # Initialize history buffers on first call or resolution change
        if self._history is None or len(self._history) != w:
            self._history = np.zeros(w, dtype=np.float32)
            self._color_history = np.zeros((w, 3), dtype=np.uint8)

        # Get current amplitude
        amp = audio.amplitude_smooth

        # Determine color from dominant frequency band
        color = self._band_color(audio, palette)

        scroll_speed = self.params.get("scroll_speed", self.SCROLL_SPEED)

        # Scroll left
        self._history = np.roll(self._history, -scroll_speed)
        self._color_history = np.roll(self._color_history, -scroll_speed, axis=0)

        # Write new values at right edge
        for i in range(scroll_speed):
            idx = w - 1 - i
            if 0 <= idx < w:
                self._history[idx] = amp
                self._color_history[idx] = color

        # Draw center line
        mid_y = h // 2
        pygame.draw.line(surface, palette.colors[0], (0, mid_y), (w, mid_y), 1)

        # Draw waveform as mirrored bars (like CDJ)
        for x in range(w):
            val = self._history[x]
            bar_h = int(val * (h // 2 - 2))
            if bar_h < 1:
                continue
            col = tuple(self._color_history[x])
            # Top half (mirrored above center)
            pygame.draw.line(surface, col, (x, mid_y - bar_h), (x, mid_y), 1)
            # Bottom half (mirrored below center)
            dim = tuple(max(0, c // 2) for c in col)
            pygame.draw.line(surface, dim, (x, mid_y), (x, mid_y + bar_h), 1)

        # Beat flash
        if audio.beat:
            flash = pygame.Surface((w, h), pygame.SRCALPHA)
            flash.fill((*palette.accent, 25))
            surface.blit(flash, (0, 0))

    def _band_color(self, audio, palette):
        """Map dominant frequency band to CDJ-style color."""
        bands = audio.bands
        if len(bands) < 7:
            return palette.colors[-1]

        # Weight bands: bass=blue, mid=green, high=red
        total = np.sum(bands) + 1e-10
        bass_weight = (bands[0] + bands[1]) / total
        mid_weight = (bands[2] + bands[3]) / total
        high_weight = (bands[4] + bands[5] + bands[6]) / total

        # Interpolate through palette based on spectral balance
        # Low frequencies -> palette start, high -> palette end
        t = mid_weight * 0.5 + high_weight * 1.0
        return palette.color_at(t)
