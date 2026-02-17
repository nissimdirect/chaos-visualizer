"""
Chaos Visualizer -- Chladni / Cymatics Mode
Simulates Chladni plate patterns: standing wave nodal lines driven by audio.

The Chladni equation:
    Z(x,y) = A * (cos(n*pi*x/L) * cos(m*pi*y/L) - cos(m*pi*x/L) * cos(n*pi*y/L))
    Nodal lines form where Z ≈ 0 (where sand collects on a vibrating plate).

Audio mapping:
    - Dominant frequency -> (n, m) mode pair (higher freq = more complex pattern)
    - Amplitude -> contrast/brightness of the pattern
    - Bass -> plate vibration intensity (blur/shake)
    - Beat -> triggers smooth transition to new (n, m) pair
    - Spectral centroid -> pattern complexity multiplier
"""

import math
import numpy as np
import pygame
from core.param_descriptor import ParamDescriptor


# Precomputed (n, m) mode pairs ordered by increasing complexity.
# Each pair produces a distinct Chladni figure.
MODE_PAIRS = [
    (1, 2), (2, 1), (1, 3), (3, 1), (2, 3), (3, 2),
    (1, 4), (4, 1), (2, 4), (4, 2), (3, 4), (4, 3),
    (1, 5), (5, 1), (2, 5), (5, 2), (3, 5), (5, 3),
    (4, 5), (5, 4), (1, 6), (6, 1), (3, 6), (6, 3),
    (5, 6), (6, 5), (2, 7), (7, 2), (4, 7), (7, 4),
    (6, 7), (7, 6), (1, 8), (8, 1), (5, 8), (8, 5),
]


class ChladniMode:
    """Chladni plate cymatics: audio-driven standing wave patterns."""

    TRANSITION_SPEED = 0.08   # How fast n/m morph between modes
    PARTICLE_COUNT = 200      # Sand particles that settle at nodal lines
    PARTICLE_SETTLE_SPEED = 0.3

    PARAMS = {
        "vibration": ParamDescriptor("vibration", "Vibration", 0.0, 10.0, 3.0, 0.5),
        "n_sand": ParamDescriptor("n_sand", "Sand Count", 50, 800, 200, 50, "int"),
        "complexity": ParamDescriptor("complexity", "Complexity", 0.02, 0.2, 0.08, 0.01),
        "blend": ParamDescriptor("blend", "Blend Speed", 0.3, 3.0, 1.0, 0.1),
    }

    def __init__(self):
        self.params = {k: v.default for k, v in self.PARAMS.items()}
        # Current and target (n, m) values (floats for smooth interpolation)
        self._n = 2.0
        self._m = 3.0
        self._target_n = 2.0
        self._target_m = 3.0

        # Pattern cache (avoid recomputing every frame if n/m hasn't changed)
        self._cache_w = 0
        self._cache_h = 0
        self._cache_n = 0.0
        self._cache_m = 0.0
        self._pattern = None  # 2D float array of Z values

        # Sand particles
        self._px = None
        self._py = None
        self._pvx = None
        self._pvy = None
        self._rng = np.random.RandomState(42)

        # Animation state
        self._phase = 0.0           # Slow phase animation
        self._vibration = 0.0       # Bass-driven plate shake
        self._mode_idx = 0          # Current index into MODE_PAIRS
        self._beat_count = 0

    def _init_particles(self, w, h):
        """Initialize sand particles at random positions."""
        self._px = self._rng.uniform(0, w, self.PARTICLE_COUNT).astype(np.float32)
        self._py = self._rng.uniform(0, h, self.PARTICLE_COUNT).astype(np.float32)
        self._pvx = np.zeros(self.PARTICLE_COUNT, dtype=np.float32)
        self._pvy = np.zeros(self.PARTICLE_COUNT, dtype=np.float32)

    def _compute_pattern(self, w, h, n, m, phase):
        """Compute the Chladni pattern Z(x, y) over the plate.

        Returns a 2D array where values near 0 = nodal lines (where sand collects).
        """
        # Normalized coordinates 0..1
        xs = np.linspace(0, 1, w, dtype=np.float32)
        ys = np.linspace(0, 1, h, dtype=np.float32)
        x_grid, y_grid = np.meshgrid(xs, ys)

        # Chladni equation with phase offset for animation
        pi = np.float32(math.pi)
        z = (np.cos(n * pi * x_grid + phase) * np.cos(m * pi * y_grid) -
             np.cos(m * pi * x_grid) * np.cos(n * pi * y_grid + phase))

        return z

    def _update_particles(self, w, h, pattern, amplitude):
        """Move particles toward nodal lines (Z ≈ 0) using gradient descent."""
        if self._px is None or len(self._px) != self.PARTICLE_COUNT:
            self._init_particles(w, h)

        # Clamp particle positions to valid indices
        ix = np.clip(self._px.astype(int), 0, w - 1)
        iy = np.clip(self._py.astype(int), 0, h - 1)

        # Compute gradient of |Z| at each particle position
        # Particles should flow downhill toward Z=0
        z_at_particle = np.abs(pattern[iy, ix])

        # Gradient via finite differences (2-pixel step for stability)
        ix_l = np.clip(ix - 2, 0, w - 1)
        ix_r = np.clip(ix + 2, 0, w - 1)
        iy_u = np.clip(iy - 2, 0, h - 1)
        iy_d = np.clip(iy + 2, 0, h - 1)

        grad_x = np.abs(pattern[iy, ix_r]) - np.abs(pattern[iy, ix_l])
        grad_y = np.abs(pattern[iy_d, ix]) - np.abs(pattern[iy_u, ix])

        # Normalize gradient
        grad_mag = np.sqrt(grad_x ** 2 + grad_y ** 2) + 1e-6
        grad_x /= grad_mag
        grad_y /= grad_mag

        # Move particles downhill (toward Z=0)
        settle = self.PARTICLE_SETTLE_SPEED * (1.0 + amplitude * 2.0)
        self._pvx = self._pvx * 0.7 - grad_x * settle
        self._pvy = self._pvy * 0.7 - grad_y * settle

        # Add vibration (bass-driven random jitter)
        if self._vibration > 0.05:
            jitter = self._vibration * 1.5
            self._pvx += self._rng.uniform(-jitter, jitter, self.PARTICLE_COUNT).astype(np.float32)
            self._pvy += self._rng.uniform(-jitter, jitter, self.PARTICLE_COUNT).astype(np.float32)

        self._px += self._pvx
        self._py += self._pvy

        # Wrap around edges (plate boundary)
        self._px = np.mod(self._px, w)
        self._py = np.mod(self._py, h)

    def render(self, surface: pygame.Surface, audio, palette):
        """Render the Chladni plate pattern with settling sand particles."""
        w, h = surface.get_size()
        surface.fill(palette.background)

        # --- Audio analysis ---
        bands = audio.bands if hasattr(audio, 'bands') and audio.bands is not None else np.zeros(7)
        bass = float(np.mean(bands[:2])) if len(bands) >= 2 else 0.0
        mids = float(np.mean(bands[2:5])) if len(bands) >= 5 else 0.0
        highs = float(np.mean(bands[5:])) if len(bands) > 5 else 0.0
        amp = float(audio.amplitude_smooth) if hasattr(audio, 'amplitude_smooth') else 0.0

        # Vibration from bass
        self._vibration = bass * 3.0

        # Beat triggers transition to a new (n, m) mode
        if hasattr(audio, 'beat') and audio.beat:
            self._beat_count += 1
            if self._beat_count % 4 == 0:  # Every 4th beat
                # Pick next mode based on spectral energy distribution
                complexity = int((mids + highs) * len(MODE_PAIRS) * 0.8)
                complexity = max(0, min(complexity, len(MODE_PAIRS) - 1))
                self._target_n, self._target_m = MODE_PAIRS[complexity]

        # Smooth interpolation toward target (n, m)
        self._n += (self._target_n - self._n) * self.TRANSITION_SPEED
        self._m += (self._target_m - self._m) * self.TRANSITION_SPEED

        # Phase animation (slow drift + amplitude boost)
        self._phase += 0.02 + amp * 0.1

        # --- Compute pattern ---
        # Only recompute if size or n/m changed enough
        n_changed = abs(self._n - self._cache_n) > 0.01 or abs(self._m - self._cache_m) > 0.01
        size_changed = (w != self._cache_w) or (h != self._cache_h)

        if n_changed or size_changed or self._pattern is None:
            self._pattern = self._compute_pattern(w, h, self._n, self._m, self._phase)
            self._cache_w = w
            self._cache_h = h
            self._cache_n = self._n
            self._cache_m = self._m
        else:
            # Still update phase even if n/m stable
            self._pattern = self._compute_pattern(w, h, self._n, self._m, self._phase)

        # --- Render pattern as colored surface ---
        # Normalize Z to 0..1 range
        z = self._pattern
        z_max = np.max(np.abs(z)) + 1e-6
        z_norm = np.abs(z) / z_max  # 0 at nodal lines, 1 at antinodes

        # Contrast boost from amplitude
        contrast = 1.0 + amp * 3.0
        z_norm = np.clip(z_norm * contrast, 0.0, 1.0)

        # Build RGB image from palette
        # Nodal lines (z_norm ≈ 0) get bright colors, antinodes get background
        # Invert: nodal lines = bright (palette accent), antinodes = dark
        brightness = 1.0 - z_norm  # Invert so nodal lines are bright

        # Get palette colors for the brightness values
        bg = palette.background
        accent = palette.accent

        # Vectorized color computation
        r = (bg[0] + brightness * (accent[0] - bg[0])).astype(np.uint8)
        g = (bg[1] + brightness * (accent[1] - bg[1])).astype(np.uint8)
        b = (bg[2] + brightness * (accent[2] - bg[2])).astype(np.uint8)

        # Stack into RGB array and blit to surface
        rgb = np.stack([r, g, b], axis=-1)
        pygame.surfarray.blit_array(surface, rgb.transpose(1, 0, 2))

        # --- Draw sand particles ---
        self._update_particles(w, h, self._pattern, amp)

        for i in range(self.PARTICLE_COUNT):
            px = int(self._px[i])
            py = int(self._py[i])
            if 0 <= px < w and 0 <= py < h:
                # Particles colored by their local Z value
                local_z = abs(self._pattern[py, px]) / z_max
                t = 1.0 - min(1.0, local_z * 2.0)  # Bright near nodal lines
                color = palette.color_at(t)
                surface.set_at((px, py), color)
                # Larger dot when near nodal line
                if local_z < 0.15:
                    for ox, oy in [(1, 0), (0, 1), (1, 1)]:
                        nx, ny = px + ox, py + oy
                        if 0 <= nx < w and 0 <= ny < h:
                            surface.set_at((nx, ny), color)

        # --- Beat flash overlay ---
        if hasattr(audio, 'beat') and audio.beat:
            flash = pygame.Surface((w, h), pygame.SRCALPHA)
            flash.fill((*palette.accent, 30))
            surface.blit(flash, (0, 0))
