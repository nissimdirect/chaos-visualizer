"""
Chaos Visualizer -- Black Hole Mode
Physics simulation: gravitational attraction, event horizon, accretion disk.

Particles are spawned at edges, attracted toward a central singularity.
They orbit, forming an accretion disk. Crossing the event horizon = consumed.
Occasional Hawking radiation ejects particles outward.
Audio drives: singularity mass (bass), accretion rate (mids), radiation (highs).
"""

import math
import numpy as np
import pygame
from core.param_descriptor import ParamDescriptor


class BlackHoleMode:
    """Gravitational singularity particle simulation driven by audio."""

    MAX_PARTICLES = 400
    EVENT_HORIZON_RATIO = 0.06   # Fraction of screen width
    ACCRETION_RATIO = 0.25       # Accretion disk radius as fraction of width
    BASE_GRAVITY = 800.0         # Gravitational constant
    SPAWN_RATE = 8               # Particles per frame
    HAWKING_PROBABILITY = 0.02   # Chance of radiation per frame

    PARAMS = {
        "mass": ParamDescriptor("mass", "Mass", 200.0, 3000.0, 800.0, 50.0),
        "accretion_rate": ParamDescriptor("accretion_rate", "Accretion", 2, 30, 8, 1, "int"),
        "spin": ParamDescriptor("spin", "Spin", 0.1, 2.0, 1.0, 0.1),
    }

    def __init__(self):
        self.params = {k: v.default for k, v in self.PARAMS.items()}
        self._x = np.zeros(self.MAX_PARTICLES, dtype=np.float32)
        self._y = np.zeros(self.MAX_PARTICLES, dtype=np.float32)
        self._vx = np.zeros(self.MAX_PARTICLES, dtype=np.float32)
        self._vy = np.zeros(self.MAX_PARTICLES, dtype=np.float32)
        self._life = np.zeros(self.MAX_PARTICLES, dtype=np.float32)
        self._color_t = np.zeros(self.MAX_PARTICLES, dtype=np.float32)
        self._mass = np.ones(self.MAX_PARTICLES, dtype=np.float32)
        self._rng = np.random.RandomState(42)
        self._next_slot = 0
        self._glow_phase = 0.0

    def _spawn_at_edge(self, count, w, h, audio, cx, cy):
        """Spawn particles at screen edges with initial velocity toward center."""
        for _ in range(count):
            slot = self._next_slot % self.MAX_PARTICLES
            self._next_slot += 1

            # Spawn on random edge
            edge = self._rng.randint(4)
            if edge == 0:    # top
                self._x[slot] = self._rng.uniform(0, w)
                self._y[slot] = 0
            elif edge == 1:  # bottom
                self._x[slot] = self._rng.uniform(0, w)
                self._y[slot] = h
            elif edge == 2:  # left
                self._x[slot] = 0
                self._y[slot] = self._rng.uniform(0, h)
            else:            # right
                self._x[slot] = w
                self._y[slot] = self._rng.uniform(0, h)

            # Initial velocity: toward center with tangential component (creates orbit)
            dx = cx - self._x[slot]
            dy = cy - self._y[slot]
            dist = max(1.0, math.sqrt(dx * dx + dy * dy))
            # Normalize direction to center
            ndx, ndy = dx / dist, dy / dist
            # Add perpendicular (tangential) component for orbital motion
            speed = self._rng.uniform(1.5, 3.5)
            tangent_strength = self._rng.uniform(0.4, 0.9)
            self._vx[slot] = (ndx * (1 - tangent_strength) + (-ndy) * tangent_strength) * speed
            self._vy[slot] = (ndy * (1 - tangent_strength) + ndx * tangent_strength) * speed

            self._life[slot] = 1.0
            # Color based on spawn position (distance gives temperature)
            self._color_t[slot] = self._rng.uniform(0.0, 1.0)
            self._mass[slot] = self._rng.uniform(0.5, 1.5)

    def _hawking_radiation(self, w, h, cx, cy, event_r):
        """Eject a particle from near the event horizon (Hawking radiation)."""
        slot = self._next_slot % self.MAX_PARTICLES
        self._next_slot += 1

        # Spawn just outside event horizon
        angle = self._rng.uniform(0, 2 * math.pi)
        r = event_r * 1.3
        self._x[slot] = cx + math.cos(angle) * r
        self._y[slot] = cy + math.sin(angle) * r

        # High velocity outward
        speed = self._rng.uniform(4.0, 8.0)
        self._vx[slot] = math.cos(angle) * speed
        self._vy[slot] = math.sin(angle) * speed

        self._life[slot] = 1.0
        self._color_t[slot] = 1.0  # Hottest color (brightest)
        self._mass[slot] = 0.3

    def render(self, surface: pygame.Surface, audio, palette):
        """Render the black hole simulation."""
        w, h = surface.get_size()
        surface.fill(palette.background)

        cx, cy = w / 2, h / 2
        event_r = w * self.EVENT_HORIZON_RATIO
        accretion_r = w * self.ACCRETION_RATIO

        # Audio-reactive parameters
        bands = audio.bands if hasattr(audio, 'bands') and audio.bands is not None else np.zeros(7)
        bass = float(np.mean(bands[:2])) if len(bands) >= 2 else 0.0
        mids = float(np.mean(bands[2:5])) if len(bands) >= 5 else 0.0
        highs = float(np.mean(bands[5:])) if len(bands) > 5 else 0.0
        amp = float(audio.amplitude_smooth) if hasattr(audio, 'amplitude_smooth') else 0.0

        # Bass drives gravity strength (more bass = stronger pull)
        base_mass = self.params.get("mass", self.BASE_GRAVITY)
        gravity = base_mass * (1.0 + bass * 3.0)
        # Mids drive spawn rate
        base_spawn = int(self.params.get("accretion_rate", self.SPAWN_RATE))
        spawn = base_spawn + int(mids * 15)
        # Highs drive Hawking radiation
        hawking_chance = self.HAWKING_PROBABILITY + highs * 0.1

        # Beat drives event horizon pulse
        beat_pulse = 1.0
        if hasattr(audio, 'beat') and audio.beat:
            beat_pulse = 1.5

        effective_event_r = event_r * beat_pulse

        # Spawn particles
        self._spawn_at_edge(spawn, w, h, audio, cx, cy)

        # Hawking radiation
        if self._rng.random() < hawking_chance:
            self._hawking_radiation(w, h, cx, cy, effective_event_r)

        # Physics update
        alive = self._life > 0
        alive_indices = np.where(alive)[0]

        if len(alive_indices) > 0:
            px = self._x[alive_indices]
            py = self._y[alive_indices]
            dx = cx - px
            dy = cy - py
            dist_sq = dx * dx + dy * dy
            dist = np.sqrt(dist_sq)
            dist = np.maximum(dist, 3.0)  # Prevent division by zero

            # Gravitational acceleration: F = G*M/r^2
            accel = gravity / dist_sq * self._mass[alive_indices]
            accel = np.minimum(accel, 15.0)  # Cap acceleration

            # Apply gravity
            ndx = dx / dist
            ndy = dy / dist
            self._vx[alive_indices] += ndx * accel * 0.016  # ~60fps dt
            self._vy[alive_indices] += ndy * accel * 0.016

            # Velocity damping near event horizon (spaghettification visual)
            near_horizon = dist < effective_event_r * 3
            if np.any(near_horizon):
                horizon_indices = alive_indices[near_horizon]
                # Stretch velocity toward center (spaghettification)
                stretch = 1.0 + (1.0 - dist[near_horizon] / (effective_event_r * 3)) * 0.5
                self._vx[horizon_indices] *= stretch
                self._vy[horizon_indices] *= stretch

            # Update positions
            self._x[alive_indices] += self._vx[alive_indices]
            self._y[alive_indices] += self._vy[alive_indices]

            # Kill particles inside event horizon
            consumed = dist < effective_event_r
            if np.any(consumed):
                self._life[alive_indices[consumed]] = 0

            # Slow life decay
            self._life[alive_indices] -= 0.002

            # Update color_t based on distance (closer = hotter)
            max_dist = math.sqrt(w * w + h * h)
            self._color_t[alive_indices] = 1.0 - np.minimum(dist / max_dist, 1.0)

        # --- Drawing ---

        # Draw accretion disk glow (ring)
        self._glow_phase += 0.03
        glow_alpha = int(25 + 15 * math.sin(self._glow_phase) + amp * 40)
        glow_alpha = max(0, min(255, glow_alpha))
        glow_surface = pygame.Surface((w, h), pygame.SRCALPHA)

        # Outer glow ring
        for ring_r in range(int(effective_event_r * 1.5), int(accretion_r), 3):
            ring_alpha = max(0, min(255, glow_alpha - int((ring_r - effective_event_r) * 0.3)))
            t = (ring_r - effective_event_r) / max(1, accretion_r - effective_event_r)
            color = palette.color_at(1.0 - t)
            pygame.draw.circle(glow_surface, (*color, ring_alpha),
                               (int(cx), int(cy)), ring_r, 1)

        surface.blit(glow_surface, (0, 0))

        # Draw particles
        for i in range(self.MAX_PARTICLES):
            if self._life[i] <= 0:
                continue
            x = int(self._x[i])
            y = int(self._y[i])
            if not (0 <= x < w and 0 <= y < h):
                continue

            color = palette.color_at(self._color_t[i])
            alpha = min(1.0, self._life[i])
            faded = tuple(int(c * alpha) for c in color)

            # Size based on proximity (closer = brighter, larger)
            dx_c = self._x[i] - cx
            dy_c = self._y[i] - cy
            dist_c = math.sqrt(dx_c * dx_c + dy_c * dy_c)

            if dist_c < accretion_r:
                # In accretion disk: draw 3x3 bright
                for ox in range(-1, 2):
                    for oy in range(-1, 2):
                        nx, ny = x + ox, y + oy
                        if 0 <= nx < w and 0 <= ny < h:
                            surface.set_at((nx, ny), faded)
            else:
                # Far away: 2x2
                surface.set_at((x, y), faded)
                if x + 1 < w:
                    surface.set_at((x + 1, y), faded)
                if y + 1 < h:
                    surface.set_at((x, y + 1), faded)
                if x + 1 < w and y + 1 < h:
                    surface.set_at((x + 1, y + 1), faded)

        # Draw event horizon (solid black circle with edge glow)
        pygame.draw.circle(surface, (0, 0, 0), (int(cx), int(cy)), int(effective_event_r))
        # Edge glow
        edge_color = palette.accent
        pygame.draw.circle(surface, edge_color, (int(cx), int(cy)), int(effective_event_r), 1)

        # Gravitational lensing hint: distort edge pixels near horizon
        # (simplified: brighten a ring just outside the event horizon)
        lens_r = int(effective_event_r * 1.2)
        lens_alpha = int(40 + amp * 60)
        lens_surface = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.circle(lens_surface, (*palette.accent, min(255, lens_alpha)),
                           (int(cx), int(cy)), lens_r, 2)
        surface.blit(lens_surface, (0, 0))
