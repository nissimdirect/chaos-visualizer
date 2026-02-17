"""
Cymatics -- Spectrum Mode
FFT frequency bars with logarithmic scale, peak hold, and decay.
"""

import numpy as np
import pygame
from core.param_descriptor import ParamDescriptor


class SpectrumMode:
    """Vertical FFT bars, logarithmic frequency distribution, peak hold."""

    NUM_BARS = 32
    PEAK_DECAY = 0.97   # Peak dots fall slowly
    BAR_DECAY = 0.85    # Bars fall faster than peaks

    PARAMS = {
        "bar_count": ParamDescriptor("bar_count", "Bars", 8, 128, 32, 4, "int"),
        "decay_rate": ParamDescriptor("decay_rate", "Decay", 0.5, 0.99, 0.85, 0.01),
        "peak_hold": ParamDescriptor("peak_hold", "Peak Hold", 0.9, 0.999, 0.97, 0.005),
    }

    def __init__(self):
        self.params = {k: v.default for k, v in self.PARAMS.items()}
        self._peaks = np.zeros(self.NUM_BARS)
        self._bar_heights = np.zeros(self.NUM_BARS)
        # Logarithmic bin edges spanning 20Hz-20kHz
        self._bin_edges = np.logspace(np.log10(20), np.log10(20000), self.NUM_BARS + 1)

    def render(self, surface: pygame.Surface, audio, palette):
        """Render spectrum bars onto surface."""
        w, h = surface.get_size()
        surface.fill(palette.background)

        if len(audio.fft_magnitudes) == 0:
            return

        # Map FFT bins to bars (logarithmic)
        freq_bins = np.fft.rfftfreq(len(audio.waveform), 1.0 / audio.SAMPLE_RATE)
        bar_values = np.zeros(self.NUM_BARS)

        for i in range(self.NUM_BARS):
            lo = self._bin_edges[i]
            hi = self._bin_edges[i + 1]
            mask = (freq_bins >= lo) & (freq_bins < hi)
            if np.any(mask):
                bar_values[i] = np.max(audio.fft_magnitudes[mask])

        # Normalize and compress dynamic range
        max_val = np.max(bar_values) if np.max(bar_values) > 0 else 1.0
        bar_values = bar_values / max_val
        bar_values = np.power(bar_values, 0.6)

        # Read params
        bar_decay = self.params.get("decay_rate", self.BAR_DECAY)
        peak_hold = self.params.get("peak_hold", self.PEAK_DECAY)

        # Smooth: bars rise instantly, fall with decay
        for i in range(self.NUM_BARS):
            if bar_values[i] > self._bar_heights[i]:
                self._bar_heights[i] = bar_values[i]
            else:
                self._bar_heights[i] *= bar_decay

        # Update peaks (sticky dots that decay slowly)
        for i in range(self.NUM_BARS):
            if self._bar_heights[i] > self._peaks[i]:
                self._peaks[i] = self._bar_heights[i]
            else:
                self._peaks[i] *= peak_hold

        # Draw bars
        bar_width = max(1, w // self.NUM_BARS)
        gap = max(1, bar_width // 4)
        actual_bar_w = max(1, bar_width - gap)

        for i in range(self.NUM_BARS):
            bar_h = int(self._bar_heights[i] * (h - 4))
            x = i * bar_width
            y = h - bar_h

            # Bar color from palette gradient
            t = i / max(1, self.NUM_BARS - 1)
            color = palette.color_at(t)

            if bar_h > 0:
                pygame.draw.rect(surface, color, (x, y, actual_bar_w, bar_h))

            # Peak dot
            peak_y = h - int(self._peaks[i] * (h - 4))
            if peak_y < h - 2:
                pygame.draw.rect(surface, palette.accent, (x, peak_y, actual_bar_w, 2))

        # Beat flash -- brief background pulse
        if audio.beat:
            flash = pygame.Surface((w, h), pygame.SRCALPHA)
            flash.fill((*palette.accent, 30))
            surface.blit(flash, (0, 0))
