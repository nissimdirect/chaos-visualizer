"""
Chaos Visualizer -- Reaction-Diffusion Mode
Gray-Scott reaction-diffusion simulation driven by audio.

Two virtual chemicals (U and V) react and diffuse across a 2D grid.
Audio controls the feed/kill rates which determine pattern formation:
    - Low feed/kill -> spots (mitosis)
    - Medium feed/kill -> stripes (coral/labyrinth)
    - High feed/kill -> waves (pulsating)

Audio mapping:
    - Bass -> feed rate (how fast chemical U is added)
    - Mids -> kill rate (how fast chemical V decays)
    - Amplitude -> diffusion speed (simulation steps per frame)
    - Beat -> seed new reaction centers
    - Highs -> perturbation noise
"""

import numpy as np
import pygame
from core.operators import EnvelopeFollower, OperatorChain
from core.param_descriptor import ParamDescriptor


# Pre-defined feed/kill pairs that produce interesting patterns
PATTERN_PRESETS = [
    (0.055, 0.062),   # Spots (mitosis)
    (0.039, 0.058),   # Worms/stripes
    (0.026, 0.051),   # Coral
    (0.034, 0.056),   # Labyrinth
    (0.014, 0.045),   # Pulsating solitons
    (0.025, 0.060),   # Mazes
    (0.078, 0.061),   # Holes
    (0.046, 0.063),   # Moving spots
]


class ReactionDiffusionMode:
    """Gray-Scott reaction-diffusion driven by audio."""

    DU = 0.16     # Diffusion rate of chemical U
    DV = 0.08     # Diffusion rate of chemical V
    STEPS_PER_FRAME = 4  # Simulation steps per render frame

    PARAMS = {
        "feed": ParamDescriptor("feed", "Feed Rate", 0.01, 0.09, 0.055, 0.002),
        "kill": ParamDescriptor("kill", "Kill Rate", 0.04, 0.07, 0.062, 0.001),
        "diffusion_u": ParamDescriptor("diffusion_u", "Diffusion U", 0.05, 0.3, 0.16, 0.01),
        "diffusion_v": ParamDescriptor("diffusion_v", "Diffusion V", 0.02, 0.15, 0.08, 0.01),
        "steps_per_frame": ParamDescriptor("steps_per_frame", "Sim Speed", 1, 12, 4, 1, "int"),
    }

    def __init__(self):
        self.params = {k: v.default for k, v in self.PARAMS.items()}
        self._u = None
        self._v = None
        self._w = 0
        self._h = 0
        self._rng = np.random.RandomState(42)
        self._frame = 0
        self._pattern_idx = 0

        # Laplacian convolution kernel (for diffusion)
        self._kernel = np.array([
            [0.05, 0.2, 0.05],
            [0.2, -1.0, 0.2],
            [0.05, 0.2, 0.05],
        ], dtype=np.float32)

        self._ops = OperatorChain({
            "env": EnvelopeFollower(attack_ms=5, release_ms=200),
        })

    def _init_grid(self, w, h):
        """Initialize reaction-diffusion grid."""
        self._w = w
        self._h = h
        # U starts at 1.0 everywhere, V starts at 0.0
        self._u = np.ones((h, w), dtype=np.float32)
        self._v = np.zeros((h, w), dtype=np.float32)

        # Seed initial reaction centers (small squares of V)
        self._seed_centers(5)

    def _seed_centers(self, count):
        """Add reaction seed points."""
        h, w = self._h, self._w
        for _ in range(count):
            cx = self._rng.randint(w * 0.2, w * 0.8)
            cy = self._rng.randint(h * 0.2, h * 0.8)
            size = self._rng.randint(2, max(3, min(w, h) // 10))
            x1 = max(0, cx - size)
            x2 = min(w, cx + size)
            y1 = max(0, cy - size)
            y2 = min(h, cy + size)
            self._v[y1:y2, x1:x2] = 1.0
            self._u[y1:y2, x1:x2] = 0.5

    def _laplacian(self, grid):
        """Compute Laplacian using convolution (wrap edges)."""
        # Pad with wrapping for toroidal boundary
        padded = np.pad(grid, 1, mode='wrap')
        h, w = grid.shape

        # Manual 3x3 convolution (faster than scipy for small kernel)
        result = np.zeros_like(grid)
        for dy in range(3):
            for dx in range(3):
                result += padded[dy:dy + h, dx:dx + w] * self._kernel[dy, dx]

        return result

    def _step(self, feed, kill, dt=1.0):
        """Run one step of Gray-Scott simulation."""
        du = self.params.get("diffusion_u", self.DU)
        dv = self.params.get("diffusion_v", self.DV)

        lu = self._laplacian(self._u)
        lv = self._laplacian(self._v)

        uvv = self._u * self._v * self._v

        self._u += dt * (du * lu - uvv + feed * (1.0 - self._u))
        self._v += dt * (dv * lv + uvv - (feed + kill) * self._v)

        # Clamp
        np.clip(self._u, 0.0, 1.0, out=self._u)
        np.clip(self._v, 0.0, 1.0, out=self._v)

    def render(self, surface: pygame.Surface, audio, palette):
        """Render reaction-diffusion simulation."""
        w, h = surface.get_size()

        if self._u is None or (self._w != w or self._h != h):
            self._init_grid(w, h)

        self._frame += 1

        # Audio
        bands = audio.bands if hasattr(audio, 'bands') and audio.bands is not None else np.zeros(7)
        bass = float(np.mean(bands[:2])) if len(bands) >= 2 else 0.0
        mids = float(np.mean(bands[2:5])) if len(bands) >= 5 else 0.0
        highs = float(np.mean(bands[5:])) if len(bands) > 5 else 0.0
        amp = float(audio.amplitude_smooth) if hasattr(audio, 'amplitude_smooth') else 0.0
        beat = hasattr(audio, 'beat') and audio.beat

        self._ops.update(audio)

        # Map audio to feed/kill rates
        # Use a base preset, then modulate with audio
        base_f, base_k = PATTERN_PRESETS[self._pattern_idx % len(PATTERN_PRESETS)]
        feed = base_f + (bass - 0.15) * 0.02   # Bass shifts feed rate
        kill = base_k + (mids - 0.1) * 0.01    # Mids shift kill rate

        # Clamp to valid Gray-Scott parameter range
        feed = max(0.01, min(0.09, feed))
        kill = max(0.04, min(0.07, kill))

        # Simulation steps (more steps when louder = faster evolution)
        base_steps = int(self.params.get("steps_per_frame", self.STEPS_PER_FRAME))
        steps = base_steps + int(amp * 4)

        for _ in range(steps):
            self._step(feed, kill)

        # Beat seeds new reaction centers
        if beat:
            self._seed_centers(2)

        # High frequency noise perturbation
        if highs > 0.1:
            noise = self._rng.random((h, w)).astype(np.float32) * highs * 0.02
            self._v += noise
            np.clip(self._v, 0.0, 1.0, out=self._v)

        # Every ~500 frames, switch base pattern
        if self._frame % 500 == 0:
            self._pattern_idx = (self._pattern_idx + 1) % len(PATTERN_PRESETS)

        # --- Render to surface ---
        # Color based on V chemical concentration
        # V=0 -> background, V=1 -> accent color
        v = self._v

        bg = palette.background
        accent = palette.accent

        # Add U channel influence for richer colors
        # Use palette gradient: low V = background, mid V = palette mid, high V = accent
        r = (bg[0] + v * (accent[0] - bg[0])).astype(np.uint8)
        g = (bg[1] + v * (accent[1] - bg[1])).astype(np.uint8)
        b = (bg[2] + v * (accent[2] - bg[2])).astype(np.uint8)

        rgb = np.stack([r, g, b], axis=-1)
        pygame.surfarray.blit_array(surface, rgb.transpose(1, 0, 2))

        # Beat flash
        if beat:
            flash = pygame.Surface((w, h), pygame.SRCALPHA)
            flash.fill((*palette.accent, 15))
            surface.blit(flash, (0, 0))
