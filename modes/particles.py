"""
Cymatics -- Particle Mode
Beat-spawned pixel rain with gravity, frequency-colored.
Particles spawn on beats, drift with gravity, colored by frequency band.
"""

import numpy as np
import pygame
from core.param_descriptor import ParamDescriptor


class ParticleMode:
    """Beat-spawned pixel rain with gravity and frequency coloring."""

    MAX_PARTICLES = 300
    GRAVITY = 0.15
    SPAWN_PER_BEAT = 20
    SPAWN_PER_FRAME = 2  # Ambient spawn even without beats

    PARAMS = {
        "particle_count": ParamDescriptor("particle_count", "Particles", 50, 1000, 300, 50, "int"),
        "gravity": ParamDescriptor("gravity", "Gravity", 0.0, 1.0, 0.15, 0.05),
        "spawn_rate": ParamDescriptor("spawn_rate", "Spawn Rate", 5, 60, 20, 5, "int"),
        "max_speed": ParamDescriptor("max_speed", "Max Speed", 0.5, 5.0, 2.0, 0.1),
    }

    def __init__(self):
        self.params = {k: v.default for k, v in self.PARAMS.items()}
        # Particle arrays: x, y, vx, vy, life, color_t
        self._x = np.zeros(self.MAX_PARTICLES, dtype=np.float32)
        self._y = np.zeros(self.MAX_PARTICLES, dtype=np.float32)
        self._vx = np.zeros(self.MAX_PARTICLES, dtype=np.float32)
        self._vy = np.zeros(self.MAX_PARTICLES, dtype=np.float32)
        self._life = np.zeros(self.MAX_PARTICLES, dtype=np.float32)  # 1.0 = new, 0.0 = dead
        self._color_t = np.zeros(self.MAX_PARTICLES, dtype=np.float32)  # Palette position
        self._rng = np.random.RandomState(42)
        self._next_slot = 0

    def _spawn(self, count, w, h, audio, palette):
        """Spawn new particles."""
        bands = audio.bands
        total = np.sum(bands) + 1e-10

        for _ in range(count):
            slot = self._next_slot % self.MAX_PARTICLES
            self._next_slot += 1

            # Spawn at top with random X
            self._x[slot] = self._rng.uniform(0, w)
            self._y[slot] = self._rng.uniform(0, h * 0.1)

            # Velocity: slight horizontal drift, downward
            self._vx[slot] = self._rng.uniform(-1.0, 1.0)
            self._vy[slot] = self._rng.uniform(0.5, 2.0)

            # Life
            self._life[slot] = 1.0

            # Color from dominant band
            # Weighted random: more likely to pick loud bands
            if total > 1e-8:
                weights = bands / np.sum(bands)
                weights = weights / weights.sum()  # Ensure exact sum to 1.0
                band_idx = self._rng.choice(len(bands), p=weights)
            else:
                band_idx = 3
            self._color_t[slot] = band_idx / max(1, len(bands) - 1)

    def render(self, surface: pygame.Surface, audio, palette):
        """Render particles onto surface."""
        w, h = surface.get_size()
        surface.fill(palette.background)

        gravity = self.params.get("gravity", self.GRAVITY)
        spawn_rate = int(self.params.get("spawn_rate", self.SPAWN_PER_BEAT))

        # Spawn particles
        if audio.beat:
            self._spawn(spawn_rate, w, h, audio, palette)
        if audio.amplitude_smooth > 0.02:
            self._spawn(self.SPAWN_PER_FRAME, w, h, audio, palette)

        # Update physics
        alive = self._life > 0
        self._vy[alive] += gravity
        self._x[alive] += self._vx[alive]
        self._y[alive] += self._vy[alive]
        self._life[alive] -= 0.008  # Slow fade

        # Kill particles that go off-screen
        out_of_bounds = (self._y > h + 10) | (self._x < -10) | (self._x > w + 10)
        self._life[out_of_bounds] = 0

        # Draw alive particles
        for i in range(self.MAX_PARTICLES):
            if self._life[i] <= 0:
                continue
            x = int(self._x[i])
            y = int(self._y[i])
            if 0 <= x < w and 0 <= y < h:
                color = palette.color_at(self._color_t[i])
                # Fade with life
                alpha = self._life[i]
                faded = tuple(int(c * alpha) for c in color)
                # Draw 2x2 pixel (chunky retro)
                surface.set_at((x, y), faded)
                if x + 1 < w:
                    surface.set_at((x + 1, y), faded)
                if y + 1 < h:
                    surface.set_at((x, y + 1), faded)
                if x + 1 < w and y + 1 < h:
                    surface.set_at((x + 1, y + 1), faded)

        # Amplitude-reactive: brighter particles when louder
        if audio.amplitude_smooth > 0.1:
            boost = min(30, int(audio.amplitude_smooth * 60))
            flash = pygame.Surface((w, h), pygame.SRCALPHA)
            flash.fill((*palette.accent, boost))
            surface.blit(flash, (0, 0))
