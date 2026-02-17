"""
Cymatics -- Oscilloscope Mode
XY Lissajous patterns + time-domain view with phosphor decay trail.
Mono input renders as diagonal line; stereo would show width.
Since we capture mono, we create pseudo-stereo via Hilbert transform.
"""

import numpy as np
import pygame
from core.param_descriptor import ParamDescriptor


class OscilloscopeMode:
    """XY oscilloscope with phosphor persistence (CRT glow decay)."""

    PHOSPHOR_DECAY = 0.92  # How quickly the trail fades (0-1)
    LINE_THICKNESS = 1

    PARAMS = {
        "phosphor_decay": ParamDescriptor("phosphor_decay", "Phosphor Decay", 0.8, 0.99, 0.92, 0.01),
        "trace_width": ParamDescriptor("trace_width", "Trace Width", 1, 4, 1, 1, "int"),
    }

    def __init__(self):
        self.params = {k: v.default for k, v in self.PARAMS.items()}
        self._decay_surface = None

    def render(self, surface: pygame.Surface, audio, palette):
        """Render oscilloscope with phosphor decay trail."""
        w, h = surface.get_size()

        # Initialize decay surface on first call or resolution change
        if self._decay_surface is None or self._decay_surface.get_size() != (w, h):
            self._decay_surface = pygame.Surface((w, h))
            self._decay_surface.fill(palette.background)

        phosphor_decay = self.params.get("phosphor_decay", self.PHOSPHOR_DECAY)
        trace_width = int(self.params.get("trace_width", self.LINE_THICKNESS))

        # Apply phosphor decay (darken previous frame toward background)
        decay_array = pygame.surfarray.pixels3d(self._decay_surface)
        bg = np.array(palette.background, dtype=np.float32)
        arr = decay_array.astype(np.float32)
        arr = arr * phosphor_decay + bg * (1 - phosphor_decay)
        decay_array[:] = np.clip(arr, 0, 255).astype(np.uint8)
        del decay_array  # Release surface lock

        # Get waveform data
        waveform = audio.waveform
        n = len(waveform)
        if n < 4:
            surface.blit(self._decay_surface, (0, 0))
            return

        # Create pseudo-stereo using Hilbert transform (90-degree phase shift)
        # This creates circular Lissajous from mono input
        analytic = np.fft.rfft(waveform)
        # Zero negative frequencies, double positive (Hilbert)
        freqs = np.fft.rfftfreq(n)
        analytic[freqs > 0] *= 2
        analytic[freqs < 0] = 0
        hilbert = np.fft.irfft(analytic, n=n).real

        # X = original signal, Y = Hilbert (90 degree shifted)
        x_signal = waveform
        y_signal = hilbert

        # Scale to surface coordinates
        cx, cy = w // 2, h // 2
        scale = min(w, h) * 0.4  # Use 80% of smaller dimension

        # Downsample for performance at low resolutions
        step = max(1, n // 512)
        xs = x_signal[::step]
        ys = y_signal[::step]

        # Convert to pixel coordinates
        px = (cx + xs * scale * 4.0).astype(np.int32)
        py = (cy + ys * scale * 4.0).astype(np.int32)

        # Clip to surface bounds
        px = np.clip(px, 0, w - 1)
        py = np.clip(py, 0, h - 1)

        # Draw connected line segments on decay surface
        points = list(zip(px.tolist(), py.tolist()))
        if len(points) > 1:
            # Use bright color from palette
            color = palette.accent
            # Draw with slight alpha variation based on amplitude
            brightness = min(1.0, audio.amplitude_smooth * 8.0 + 0.3)
            draw_color = tuple(int(c * brightness) for c in color)
            pygame.draw.lines(self._decay_surface, draw_color, False, points, trace_width)

        # Also draw time-domain waveform at bottom (small)
        td_h = h // 6  # Bottom 1/6 of screen
        td_y = h - td_h - 2
        pygame.draw.line(self._decay_surface, palette.colors[1],
                         (0, td_y + td_h // 2), (w, td_y + td_h // 2), 1)

        step_td = max(1, n // w)
        for x in range(0, w - 1):
            idx = x * step_td
            if idx >= n - step_td:
                break
            y1 = td_y + td_h // 2 + int(waveform[idx] * td_h * 2)
            y2 = td_y + td_h // 2 + int(waveform[idx + step_td] * td_h * 2)
            y1 = max(td_y, min(td_y + td_h, y1))
            y2 = max(td_y, min(td_y + td_h, y2))
            pygame.draw.line(self._decay_surface, palette.colors[-1], (x, y1), (x + 1, y2), 1)

        # Blit decay surface to output
        surface.blit(self._decay_surface, (0, 0))

        # Beat flash
        if audio.beat:
            flash = pygame.Surface((w, h), pygame.SRCALPHA)
            flash.fill((*palette.accent, 20))
            surface.blit(flash, (0, 0))
