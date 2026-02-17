"""
Chaos Visualizer -- Ruben's Tube Mode
Row of "flames" whose height = FFT magnitude at each frequency band.

A Ruben's Tube is a physics demonstration: a tube filled with flammable gas
with holes drilled along the top. Sound waves create standing wave pressure
nodes, causing flames of varying height. Higher pressure = taller flame.

Audio mapping:
    - FFT magnitudes -> individual flame heights (standing wave pattern)
    - Amplitude -> overall brightness / flame glow
    - Bass -> flame width / base intensity
    - Beat -> flame flash / color shift
"""

import math
import numpy as np
import pygame
from core.operators import EnvelopeFollower, OperatorChain
from core.param_descriptor import ParamDescriptor


class RubensTubeMode:
    """Ruben's Tube: FFT-driven flame heights in a row."""

    NUM_FLAMES = 48        # Number of flame columns
    FLAME_DECAY = 0.85     # How fast flames shrink
    MAX_HEIGHT_RATIO = 0.7  # Max flame height as fraction of screen height
    FLICKER_AMOUNT = 0.15   # Random flicker per frame

    PARAMS = {
        "num_flames": ParamDescriptor("num_flames", "Flames", 12, 96, 48, 4, "int"),
        "decay": ParamDescriptor("decay", "Decay", 0.5, 0.99, 0.85, 0.01),
        "max_height": ParamDescriptor("max_height", "Max Height", 0.3, 0.95, 0.7, 0.05),
        "flicker": ParamDescriptor("flicker", "Flicker", 0.0, 0.5, 0.15, 0.05),
    }

    def __init__(self):
        self.params = {k: v.default for k, v in self.PARAMS.items()}
        self._heights = np.zeros(self.NUM_FLAMES, dtype=np.float32)
        self._targets = np.zeros(self.NUM_FLAMES, dtype=np.float32)
        self._rng = np.random.RandomState(42)
        self._frame = 0

        self._ops = OperatorChain({
            "env": EnvelopeFollower(attack_ms=5, release_ms=80),
        })

    def _map_fft_to_flames(self, fft_magnitudes):
        """Map FFT bins to flame positions with logarithmic spacing."""
        n_fft = len(fft_magnitudes)
        if n_fft < 2:
            return np.zeros(self.NUM_FLAMES, dtype=np.float32)

        flames = np.zeros(self.NUM_FLAMES, dtype=np.float32)

        # Logarithmic edges for perceptual balance
        log_edges = np.logspace(
            math.log10(1),
            math.log10(max(2, n_fft // 2)),
            self.NUM_FLAMES + 1,
        ).astype(int)

        for i in range(self.NUM_FLAMES):
            lo = max(1, log_edges[i])
            hi = max(lo + 1, log_edges[i + 1])
            hi = min(hi, n_fft)
            if lo < hi:
                flames[i] = np.max(fft_magnitudes[lo:hi])

        return flames

    def render(self, surface: pygame.Surface, audio, palette):
        """Render Ruben's Tube flames."""
        w, h = surface.get_size()
        surface.fill(palette.background)

        self._frame += 1

        # Audio
        bands = audio.bands if hasattr(audio, 'bands') and audio.bands is not None else np.zeros(7)
        bass = float(np.mean(bands[:2])) if len(bands) >= 2 else 0.0
        amp = float(audio.amplitude_smooth) if hasattr(audio, 'amplitude_smooth') else 0.0
        beat = hasattr(audio, 'beat') and audio.beat

        self._ops.update(audio)

        # Map FFT to flame targets
        fft = audio.fft_magnitudes if hasattr(audio, 'fft_magnitudes') else np.zeros(1025)
        self._targets = self._map_fft_to_flames(fft)

        flame_decay = self.params.get("decay", self.FLAME_DECAY)
        max_height_ratio = self.params.get("max_height", self.MAX_HEIGHT_RATIO)
        flicker_amount = self.params.get("flicker", self.FLICKER_AMOUNT)

        # Smooth flame heights (fast attack, slower decay)
        for i in range(self.NUM_FLAMES):
            target = self._targets[i] * 8.0  # Scale up for visibility
            target = min(1.0, target)
            if target > self._heights[i]:
                self._heights[i] += 0.4 * (target - self._heights[i])
            else:
                self._heights[i] *= flame_decay

        # Tube geometry
        tube_y = int(h * 0.85)  # Tube position (bottom 15%)
        tube_h = max(3, int(h * 0.04))  # Tube thickness
        max_flame_h = int(h * max_height_ratio)
        flame_w = max(2, w // self.NUM_FLAMES)
        gap = max(1, (w - flame_w * self.NUM_FLAMES) // (self.NUM_FLAMES + 1))

        # --- Draw tube (metal pipe) ---
        tube_color = tuple(min(255, c + 30) for c in palette.background)
        pygame.draw.rect(surface, tube_color, (0, tube_y, w, tube_h))
        # Tube highlight
        highlight = tuple(min(255, c + 50) for c in palette.background)
        pygame.draw.line(surface, highlight, (0, tube_y), (w, tube_y), 1)

        # --- Draw flames ---
        for i in range(self.NUM_FLAMES):
            flame_height = int(self._heights[i] * max_flame_h)
            if flame_height < 2:
                continue

            # Flicker
            flicker = 1.0 + self._rng.uniform(-flicker_amount, flicker_amount)
            flame_height = int(flame_height * flicker)
            flame_height = max(1, min(max_flame_h, flame_height))

            x = gap + i * (flame_w + gap)
            base_y = tube_y

            # Draw flame body (multiple layers for gradient)
            num_layers = min(flame_height, 12)
            for layer in range(num_layers):
                t_layer = layer / max(1, num_layers - 1)
                # Bottom = hot (palette high), Top = cool (palette low)
                color_t = 1.0 - t_layer

                # Beat shifts color hotter
                if beat:
                    color_t = min(1.0, color_t + 0.2)

                color = palette.color_at(color_t)

                # Layer geometry (narrower toward top)
                layer_h = flame_height // num_layers + 1
                layer_y = base_y - int(t_layer * flame_height)
                layer_width = max(1, int(flame_w * (1.0 - t_layer * 0.6)))  # Taper
                layer_x = x + (flame_w - layer_width) // 2

                # Alpha fade toward top
                alpha_factor = 1.0 - t_layer * 0.4
                faded = tuple(int(c * alpha_factor) for c in color)

                pygame.draw.rect(surface, faded,
                                 (layer_x, layer_y - layer_h, layer_width, layer_h))

            # Flame tip (brightest pixel)
            tip_y = base_y - flame_height
            tip_x = x + flame_w // 2
            if 0 <= tip_x < w and 0 <= tip_y < h:
                surface.set_at((tip_x, tip_y), palette.accent)

            # Base glow (hottest point)
            glow_surface = pygame.Surface((flame_w + 4, 6), pygame.SRCALPHA)
            glow_alpha = int(40 + amp * 60 + bass * 40)
            glow_color = palette.color_at(1.0)
            glow_surface.fill((*glow_color, min(255, glow_alpha)))
            surface.blit(glow_surface, (x - 2, base_y - 4))

        # --- Tube holes (dots along tube) ---
        for i in range(self.NUM_FLAMES):
            x = gap + i * (flame_w + gap) + flame_w // 2
            hole_color = tuple(max(0, c - 20) for c in palette.background)
            if 0 <= x < w:
                pygame.draw.circle(surface, hole_color, (x, tube_y + tube_h // 2), max(1, flame_w // 3))

        # Beat flash
        if beat:
            flash = pygame.Surface((w, h), pygame.SRCALPHA)
            flash.fill((*palette.accent, 20))
            surface.blit(flash, (0, 0))
