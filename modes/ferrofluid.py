"""
Chaos Visualizer -- Ferrofluid Mode
Simulates ferrofluid-like magnetic particle blobs driven by audio.

Inspired by Nigel Stanford's cymatics video. Particles form organic,
spiky magnetic-looking shapes that react to sound. Uses Perlin-style
noise fields and attraction/repulsion forces.

Audio mapping:
    - Bass -> blob size / attraction strength (magnetic field intensity)
    - Mids -> spike count / surface tension
    - Highs -> shimmer / edge sparkle
    - Amplitude -> overall energy / movement speed
    - Beat -> magnetic pulse (sudden expansion then contraction)
"""

import math
import numpy as np
import pygame
from core.operators import EnvelopeFollower, LFO, OperatorChain
from core.param_descriptor import ParamDescriptor


class FerrofluidMode:
    """Magnetic ferrofluid particle simulation driven by audio."""

    NUM_PARTICLES = 500
    NUM_ATTRACTORS = 5       # Magnetic poles
    BASE_ATTRACTION = 2.0
    REPULSION_DIST = 8.0     # Particles repel when closer than this
    DAMPING = 0.92

    PARAMS = {
        "num_particles": ParamDescriptor("num_particles", "Particles", 50, 2000, 500, 50, "int"),
        "attraction": ParamDescriptor("attraction", "Attraction", 0.1, 10.0, 2.0, 0.1),
        "damping": ParamDescriptor("damping", "Damping", 0.8, 0.99, 0.92, 0.01),
        "num_attractors": ParamDescriptor("num_attractors", "Poles", 1, 10, 5, 1, "int"),
    }

    def __init__(self):
        self.params = {k: v.default for k, v in self.PARAMS.items()}
        self._px = None
        self._py = None
        self._vx = None
        self._vy = None
        self._rng = np.random.RandomState(42)

        # Attractor positions (recalculated per frame)
        self._ax = np.zeros(self.NUM_ATTRACTORS, dtype=np.float32)
        self._ay = np.zeros(self.NUM_ATTRACTORS, dtype=np.float32)
        self._attractor_phase = np.zeros(self.NUM_ATTRACTORS, dtype=np.float32)

        # Pulse state (beat-reactive)
        self._pulse = 0.0
        self._frame = 0

        # Operator chain
        self._ops = OperatorChain({
            "bass_env": EnvelopeFollower(attack_ms=3, release_ms=120),
            "shimmer": LFO(rate_hz=3.0, waveform='sine', depth=0.5, offset=0.5),
            "drift": LFO(rate_hz=0.2, waveform='triangle', depth=1.0, offset=0.5),
        })

    def _init_particles(self, w, h):
        """Spawn particles clustered around center."""
        cx, cy = w / 2, h / 2
        self._px = (self._rng.normal(cx, w * 0.15, self.NUM_PARTICLES)).astype(np.float32)
        self._py = (self._rng.normal(cy, h * 0.15, self.NUM_PARTICLES)).astype(np.float32)
        self._vx = np.zeros(self.NUM_PARTICLES, dtype=np.float32)
        self._vy = np.zeros(self.NUM_PARTICLES, dtype=np.float32)
        # Initialize attractor phases
        self._attractor_phase = self._rng.uniform(0, 2 * math.pi, self.NUM_ATTRACTORS).astype(np.float32)

    def _update_attractors(self, w, h, bass, mids):
        """Move magnetic pole attractors based on audio."""
        cx, cy = w / 2, h / 2
        radius = min(w, h) * 0.2 * (1.0 + bass * 0.5)

        for i in range(self.NUM_ATTRACTORS):
            self._attractor_phase[i] += 0.02 + mids * 0.03
            angle = self._attractor_phase[i] + (2 * math.pi * i / self.NUM_ATTRACTORS)
            self._ax[i] = cx + math.cos(angle) * radius
            self._ay[i] = cy + math.sin(angle) * radius

    def render(self, surface: pygame.Surface, audio, palette):
        """Render ferrofluid simulation."""
        w, h = surface.get_size()
        surface.fill(palette.background)

        if self._px is None:
            self._init_particles(w, h)

        self._frame += 1

        # Audio analysis
        bands = audio.bands if hasattr(audio, 'bands') and audio.bands is not None else np.zeros(7)
        bass = float(np.mean(bands[:2])) if len(bands) >= 2 else 0.0
        mids = float(np.mean(bands[2:5])) if len(bands) >= 5 else 0.0
        highs = float(np.mean(bands[5:])) if len(bands) > 5 else 0.0
        amp = float(audio.amplitude_smooth) if hasattr(audio, 'amplitude_smooth') else 0.0

        # Update operators
        self._ops.update(audio)

        # Beat pulse
        if hasattr(audio, 'beat') and audio.beat:
            self._pulse = 1.0
        self._pulse *= 0.88

        # Update attractors
        self._update_attractors(w, h, bass, mids)

        # --- Physics ---
        cx, cy = w / 2.0, h / 2.0

        # Attraction to nearest attractor
        base_attraction = self.params.get("attraction", self.BASE_ATTRACTION)
        attraction_strength = base_attraction * (1.0 + bass * 4.0 + self._pulse * 3.0)

        # Central gravity (keeps blob together)
        dx_center = cx - self._px
        dy_center = cy - self._py
        dist_center = np.sqrt(dx_center ** 2 + dy_center ** 2) + 1e-4
        central_force = 0.1 + amp * 0.2
        self._vx += (dx_center / dist_center) * central_force
        self._vy += (dy_center / dist_center) * central_force

        # Attraction to nearest magnetic pole
        for i in range(self.NUM_ATTRACTORS):
            dx = self._ax[i] - self._px
            dy = self._ay[i] - self._py
            dist = np.sqrt(dx ** 2 + dy ** 2) + 1e-4

            # Inverse distance attraction (stronger when close)
            force = attraction_strength / (dist + 10.0)
            force = np.minimum(force, 2.0)  # Cap

            self._vx += (dx / dist) * force
            self._vy += (dy / dist) * force

        # Pulse: temporary outward explosion
        if self._pulse > 0.3:
            dx_out = self._px - cx
            dy_out = self._py - cy
            dist_out = np.sqrt(dx_out ** 2 + dy_out ** 2) + 1e-4
            push = self._pulse * 2.0
            self._vx += (dx_out / dist_out) * push
            self._vy += (dy_out / dist_out) * push

        # Damping
        damping = self.params.get("damping", self.DAMPING)
        self._vx *= damping
        self._vy *= damping

        # Update positions
        self._px += self._vx
        self._py += self._vy

        # Soft boundary (push back from edges)
        margin = 10.0
        self._vx += np.where(self._px < margin, 0.5, 0.0)
        self._vx += np.where(self._px > w - margin, -0.5, 0.0)
        self._vy += np.where(self._py < margin, 0.5, 0.0)
        self._vy += np.where(self._py > h - margin, -0.5, 0.0)

        # Clamp
        self._px = np.clip(self._px, 0, w - 1)
        self._py = np.clip(self._py, 0, h - 1)

        # --- Drawing ---

        # Draw attractor glow (magnetic poles)
        glow_surface = pygame.Surface((w, h), pygame.SRCALPHA)
        for i in range(self.NUM_ATTRACTORS):
            ax, ay = int(self._ax[i]), int(self._ay[i])
            if 0 <= ax < w and 0 <= ay < h:
                glow_r = int(8 + bass * 12)
                glow_alpha = int(30 + amp * 40)
                color = palette.color_at(i / max(1, self.NUM_ATTRACTORS - 1))
                pygame.draw.circle(glow_surface, (*color, min(255, glow_alpha)),
                                   (ax, ay), glow_r)
        surface.blit(glow_surface, (0, 0))

        # Draw particles
        shimmer = self._ops.shimmer
        for i in range(self.NUM_PARTICLES):
            x = int(self._px[i])
            y = int(self._py[i])
            if not (0 <= x < w and 0 <= y < h):
                continue

            # Color based on velocity (faster = brighter)
            speed = math.sqrt(self._vx[i] ** 2 + self._vy[i] ** 2)
            t = min(1.0, speed * 0.3)

            # Add shimmer from highs
            t = min(1.0, t + highs * shimmer * 0.3)

            color = palette.color_at(t)

            # Size based on density (more particles nearby = larger dot)
            surface.set_at((x, y), color)
            # Larger particle for fast-moving ones (spike tips)
            if speed > 2.0:
                for ox, oy in [(1, 0), (0, 1), (-1, 0), (0, -1)]:
                    nx, ny = x + ox, y + oy
                    if 0 <= nx < w and 0 <= ny < h:
                        surface.set_at((nx, ny), color)

        # Beat flash
        if hasattr(audio, 'beat') and audio.beat:
            flash = pygame.Surface((w, h), pygame.SRCALPHA)
            flash.fill((*palette.accent, 20))
            surface.blit(flash, (0, 0))
