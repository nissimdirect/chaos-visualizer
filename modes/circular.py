"""
Chaos Visualizer -- Circular Spectrum Mode
Radial FFT bars arranged in a circle. The classic YouTube music visualizer aesthetic.

Audio mapping:
    - FFT magnitudes -> bar heights radiating outward from center
    - Amplitude -> ring glow intensity
    - Beat -> ring pulse (expand/contract)
    - Bass -> center circle size
    - Frequency position -> color from palette (low=0.0, high=1.0)
"""

import math
import numpy as np
import pygame
from core.param_descriptor import ParamDescriptor


class CircularMode:
    """Radial spectrum analyzer: FFT bars arranged in a circle."""

    NUM_BARS = 64         # Number of bars around the circle
    MIN_RADIUS = 0.15     # Inner circle as fraction of half-width
    MAX_BAR_LEN = 0.35    # Max bar length as fraction of half-width
    BAR_DECAY = 0.85      # Peak hold decay rate
    GLOW_RINGS = 3        # Number of glow rings

    PARAMS = {
        "bar_count": ParamDescriptor("bar_count", "Bars", 16, 128, 64, 8, "int"),
        "inner_radius": ParamDescriptor("inner_radius", "Inner Radius", 0.05, 0.4, 0.15, 0.05),
        "peak_hold": ParamDescriptor("peak_hold", "Peak Hold", 0.7, 0.99, 0.85, 0.01),
    }

    def __init__(self):
        self.params = {k: v.default for k, v in self.PARAMS.items()}
        self._peaks = np.zeros(self.NUM_BARS, dtype=np.float32)
        self._smooth_bars = np.zeros(self.NUM_BARS, dtype=np.float32)
        self._pulse = 0.0
        self._glow_phase = 0.0

    def _map_fft_to_bars(self, fft_magnitudes):
        """Map FFT magnitudes to NUM_BARS bins with logarithmic frequency spacing."""
        n_fft = len(fft_magnitudes)
        if n_fft < 2:
            return np.zeros(self.NUM_BARS, dtype=np.float32)

        bars = np.zeros(self.NUM_BARS, dtype=np.float32)

        # Logarithmic bin edges: more resolution in low frequencies
        # Map bins 1..n_fft/2 logarithmically across NUM_BARS
        log_edges = np.logspace(
            math.log10(1),
            math.log10(max(2, n_fft // 2)),
            self.NUM_BARS + 1,
        ).astype(int)

        for i in range(self.NUM_BARS):
            lo = max(1, log_edges[i])
            hi = max(lo + 1, log_edges[i + 1])
            hi = min(hi, n_fft)
            if lo < hi:
                bars[i] = np.max(fft_magnitudes[lo:hi])

        return bars

    def render(self, surface: pygame.Surface, audio, palette):
        """Render circular spectrum onto surface."""
        w, h = surface.get_size()
        surface.fill(palette.background)

        cx, cy = w / 2, h / 2
        half = min(w, h) / 2

        # --- Audio analysis ---
        amp = float(audio.amplitude_smooth) if hasattr(audio, 'amplitude_smooth') else 0.0
        beat = hasattr(audio, 'beat') and audio.beat
        bands = audio.bands if hasattr(audio, 'bands') and audio.bands is not None else np.zeros(7)
        bass = float(np.mean(bands[:2])) if len(bands) >= 2 else 0.0

        # Map FFT to bars
        fft_mags = audio.fft_magnitudes if hasattr(audio, 'fft_magnitudes') else np.zeros(1025)
        raw_bars = self._map_fft_to_bars(fft_mags)

        # Smooth bars
        alpha = 0.3
        self._smooth_bars += alpha * (raw_bars - self._smooth_bars)

        # Peak hold
        self._peaks = np.maximum(self._peaks * self.BAR_DECAY, self._smooth_bars)

        # Beat pulse
        if beat:
            self._pulse = 1.0
        self._pulse *= 0.9

        # Inner radius (bass-reactive)
        inner_r = half * (self.MIN_RADIUS + bass * 0.08 + self._pulse * 0.05)

        # --- Draw glow rings ---
        self._glow_phase += 0.05
        glow_surface = pygame.Surface((w, h), pygame.SRCALPHA)
        for ring in range(self.GLOW_RINGS):
            ring_r = inner_r - 2 - ring * 2
            if ring_r < 3:
                break
            glow_alpha = int((20 + amp * 40) * (1.0 - ring * 0.3))
            glow_alpha = max(0, min(255, glow_alpha))
            color = palette.color_at(0.5 + 0.2 * math.sin(self._glow_phase))
            pygame.draw.circle(glow_surface, (*color, glow_alpha),
                               (int(cx), int(cy)), int(ring_r), 1)
        surface.blit(glow_surface, (0, 0))

        # --- Draw inner circle ---
        inner_color = palette.color_at(0.2 + bass * 0.3)
        pygame.draw.circle(surface, inner_color, (int(cx), int(cy)), max(1, int(inner_r)), 1)

        # --- Draw spectrum bars ---
        max_bar = half * self.MAX_BAR_LEN
        angle_step = 2 * math.pi / self.NUM_BARS

        for i in range(self.NUM_BARS):
            angle = i * angle_step - math.pi / 2  # Start from top

            # Bar height from smoothed FFT
            bar_val = self._smooth_bars[i]
            bar_len = min(bar_val * max_bar * 8.0, max_bar)  # Scale up for visibility

            # Peak height
            peak_val = self._peaks[i]
            peak_len = min(peak_val * max_bar * 8.0, max_bar)

            if bar_len < 1 and peak_len < 1:
                continue

            # Color from palette position (frequency -> color)
            t = i / max(1, self.NUM_BARS - 1)
            color = palette.color_at(t)

            # Bar start and end points
            cos_a = math.cos(angle)
            sin_a = math.sin(angle)

            x1 = int(cx + cos_a * inner_r)
            y1 = int(cy + sin_a * inner_r)
            x2 = int(cx + cos_a * (inner_r + bar_len))
            y2 = int(cy + sin_a * (inner_r + bar_len))

            # Draw bar line
            pygame.draw.line(surface, color, (x1, y1), (x2, y2), 1)

            # Draw peak dot
            if peak_len > bar_len + 2:
                px = int(cx + cos_a * (inner_r + peak_len))
                py = int(cy + sin_a * (inner_r + peak_len))
                if 0 <= px < w and 0 <= py < h:
                    surface.set_at((px, py), palette.accent)

        # --- Mirror bars (inner, pointing inward) ---
        for i in range(self.NUM_BARS):
            angle = i * angle_step - math.pi / 2
            bar_val = self._smooth_bars[i]
            bar_len = min(bar_val * max_bar * 3.0, inner_r * 0.6)

            if bar_len < 1:
                continue

            t = i / max(1, self.NUM_BARS - 1)
            color = palette.color_at(t)
            # Dim the inner bars
            color = tuple(max(0, c // 2) for c in color)

            cos_a = math.cos(angle)
            sin_a = math.sin(angle)

            x1 = int(cx + cos_a * inner_r)
            y1 = int(cy + sin_a * inner_r)
            x2 = int(cx + cos_a * max(2, inner_r - bar_len))
            y2 = int(cy + sin_a * max(2, inner_r - bar_len))

            pygame.draw.line(surface, color, (x1, y1), (x2, y2), 1)

        # --- Beat flash ---
        if beat:
            flash = pygame.Surface((w, h), pygame.SRCALPHA)
            flash.fill((*palette.accent, 25))
            surface.blit(flash, (0, 0))
