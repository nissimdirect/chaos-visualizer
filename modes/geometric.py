"""
Chaos Visualizer -- Geometric Mode
Procedural audio-reactive geometric shapes: polygons, spirals, starbursts.

Inspired by Ganz Graf (Autechre/Rutterford) and selfmodify (procedural geometry).
Clean geometric forms that morph and rotate in response to audio.

Audio mapping:
    - Bass -> shape scale / breathing
    - Mids -> vertex count / polygon complexity
    - Highs -> rotation speed
    - Amplitude -> line brightness
    - Beat -> shape morph / vertex explosion
    - Spectral centroid (via operator) -> spiral tightness
"""

import math
import numpy as np
import pygame
from core.operators import EnvelopeFollower, LFO, SpectralCentroid, OperatorChain
from core.param_descriptor import ParamDescriptor


class GeometricMode:
    """Procedural geometric shapes driven by audio."""

    NUM_SHAPES = 3        # Layered shapes
    BASE_VERTICES = 5     # Minimum vertices
    MAX_VERTICES = 12     # Maximum vertices

    PARAMS = {
        "num_shapes": ParamDescriptor("num_shapes", "Layers", 1, 6, 3, 1, "int"),
        "base_vertices": ParamDescriptor("base_vertices", "Min Vertices", 3, 8, 5, 1, "int"),
        "max_vertices": ParamDescriptor("max_vertices", "Max Vertices", 5, 24, 12, 1, "int"),
        "morph_speed": ParamDescriptor("morph_speed", "Morph Speed", 0.8, 0.99, 0.93, 0.01),
    }

    def __init__(self):
        self.params = {k: v.default for k, v in self.PARAMS.items()}
        self._rotation = [0.0, 0.0, 0.0]   # Per-shape rotation
        self._scale = [1.0, 1.0, 1.0]       # Per-shape scale
        self._vertices = [5, 7, 3]           # Per-shape vertex count
        self._morph = 0.0                    # Morph factor (0=polygon, 1=star)
        self._spiral_phase = 0.0
        self._frame = 0

        self._ops = OperatorChain({
            "bass_env": EnvelopeFollower(attack_ms=3, release_ms=150),
            "centroid": SpectralCentroid(smooth=0.1),
            "rotate_lfo": LFO(rate_hz=0.15, waveform='sine', depth=0.3, offset=0.5),
            "breathe_lfo": LFO(rate_hz=0.3, waveform='sine', depth=0.4, offset=0.6),
        })

    def _draw_polygon(self, surface, cx, cy, radius, n_vertices, rotation, morph, color, line_width=1):
        """Draw a polygon/star shape."""
        points = []
        for i in range(n_vertices * 2):
            angle = rotation + (math.pi * 2 * i) / (n_vertices * 2)

            if i % 2 == 0:
                # Outer vertex
                r = radius
            else:
                # Inner vertex (star point) — morph controls depth
                r = radius * (1.0 - morph * 0.5)

            x = cx + math.cos(angle) * r
            y = cy + math.sin(angle) * r
            points.append((int(x), int(y)))

        if len(points) >= 3:
            pygame.draw.polygon(surface, color, points, line_width)

    def _draw_spiral(self, surface, cx, cy, max_radius, turns, tightness, rotation, color):
        """Draw an audio-reactive spiral."""
        points = []
        steps = int(turns * 60)
        for i in range(steps):
            t = i / max(1, steps - 1)
            angle = rotation + t * turns * 2 * math.pi
            r = t * max_radius * tightness
            x = cx + math.cos(angle) * r
            y = cy + math.sin(angle) * r
            points.append((int(x), int(y)))

        if len(points) >= 2:
            pygame.draw.lines(surface, color, False, points, 1)

    def render(self, surface: pygame.Surface, audio, palette):
        """Render geometric shapes."""
        w, h = surface.get_size()
        surface.fill(palette.background)

        self._frame += 1

        # Audio
        bands = audio.bands if hasattr(audio, 'bands') and audio.bands is not None else np.zeros(7)
        bass = float(np.mean(bands[:2])) if len(bands) >= 2 else 0.0
        mids = float(np.mean(bands[2:5])) if len(bands) >= 5 else 0.0
        highs = float(np.mean(bands[5:])) if len(bands) > 5 else 0.0
        amp = float(audio.amplitude_smooth) if hasattr(audio, 'amplitude_smooth') else 0.0
        beat = hasattr(audio, 'beat') and audio.beat

        # Update operators
        self._ops.update(audio)

        cx, cy = w / 2, h / 2
        base_radius = min(w, h) * 0.3

        morph_speed = self.params.get("morph_speed", 0.93)
        base_v = int(self.params.get("base_vertices", self.BASE_VERTICES))
        max_v = int(self.params.get("max_vertices", self.MAX_VERTICES))

        # Beat morphs shape
        if beat:
            self._morph = min(1.0, self._morph + 0.4)
        self._morph *= morph_speed

        # --- Shape 1: Large outer polygon ---
        n1 = base_v + int(mids * (max_v - base_v))
        n1 = max(3, min(max_v, n1))
        self._vertices[0] = n1

        scale1 = base_radius * (0.8 + bass * 0.4 + self._ops.breathe_lfo * 0.2)
        self._rotation[0] += 0.005 + highs * 0.03
        color1 = palette.color_at(0.3 + amp * 0.3)

        self._draw_polygon(surface, cx, cy, scale1, n1,
                           self._rotation[0], self._morph * 0.6, color1, 1)

        # --- Shape 2: Medium inner polygon (counter-rotating) ---
        n2 = max(3, n1 - 2)
        scale2 = scale1 * 0.6
        self._rotation[1] -= 0.008 + highs * 0.02
        color2 = palette.color_at(0.6 + amp * 0.2)

        self._draw_polygon(surface, cx, cy, scale2, n2,
                           self._rotation[1], self._morph, color2, 1)

        # --- Shape 3: Small innermost (fast rotation) ---
        n3 = max(3, 3 + int(highs * 5))
        scale3 = scale2 * 0.5
        self._rotation[2] += 0.015 + mids * 0.04
        color3 = palette.color_at(0.8 + amp * 0.2)

        self._draw_polygon(surface, cx, cy, scale3, n3,
                           self._rotation[2], self._morph * 1.2, color3, 1)

        # --- Spiral overlay ---
        self._spiral_phase += 0.02 + amp * 0.05
        spiral_tightness = 0.5 + self._ops.centroid * 0.5
        spiral_color = palette.color_at(0.5)
        # Dim the spiral
        spiral_color = tuple(max(0, c // 3) for c in spiral_color)

        self._draw_spiral(surface, cx, cy, scale1 * 0.9,
                          turns=2 + mids * 3,
                          tightness=spiral_tightness,
                          rotation=self._spiral_phase,
                          color=spiral_color)

        # --- Connecting lines (vertices of outer to inner) ---
        if amp > 0.1:
            line_alpha = min(1.0, amp * 2)
            for i in range(min(n1, n2)):
                angle_out = self._rotation[0] + (2 * math.pi * i * 2) / (n1 * 2)
                angle_in = self._rotation[1] + (2 * math.pi * i * 2) / (n2 * 2)

                x1 = int(cx + math.cos(angle_out) * scale1)
                y1 = int(cy + math.sin(angle_out) * scale1)
                x2 = int(cx + math.cos(angle_in) * scale2)
                y2 = int(cy + math.sin(angle_in) * scale2)

                conn_color = palette.color_at(i / max(1, n1 - 1))
                conn_color = tuple(int(c * line_alpha * 0.4) for c in conn_color)
                pygame.draw.line(surface, conn_color, (x1, y1), (x2, y2), 1)

        # --- Center dot ---
        dot_r = max(1, int(2 + bass * 4 + self._morph * 3))
        pygame.draw.circle(surface, palette.accent, (int(cx), int(cy)), dot_r)

        # Beat flash
        if beat:
            flash = pygame.Surface((w, h), pygame.SRCALPHA)
            flash.fill((*palette.accent, 25))
            surface.blit(flash, (0, 0))
