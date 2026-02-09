"""
Chaos Visualizer -- Color Palettes
7 built-in palettes for the retro aesthetic.
Each palette: background, colors (gradient low->high), accent.
"""

from typing import List, Tuple

Color = Tuple[int, int, int]


class Palette:
    """A color palette with background, gradient colors, and accent."""

    def __init__(self, name: str, background: Color, colors: List[Color], accent: Color):
        self.name = name
        self.background = background
        self.colors = colors
        self.accent = accent

    def color_at(self, t: float) -> Color:
        """Get interpolated color at position t (0.0-1.0)."""
        t = max(0.0, min(1.0, t))
        n = len(self.colors) - 1
        if n <= 0:
            return self.colors[0]
        idx = t * n
        lo = int(idx)
        hi = min(lo + 1, n)
        frac = idx - lo
        r = int(self.colors[lo][0] + frac * (self.colors[hi][0] - self.colors[lo][0]))
        g = int(self.colors[lo][1] + frac * (self.colors[hi][1] - self.colors[lo][1]))
        b = int(self.colors[lo][2] + frac * (self.colors[hi][2] - self.colors[lo][2]))
        return (r, g, b)


# --- The 6 built-in palettes ---

GAMEBOY = Palette(
    name="Game Boy",
    background=(15, 56, 15),
    colors=[(15, 56, 15), (48, 98, 48), (139, 172, 15), (155, 188, 15)],
    accent=(155, 188, 15),
)

NEON_PINK = Palette(
    name="Neon Pink",
    background=(10, 0, 15),
    colors=[(80, 0, 80), (200, 0, 100), (255, 50, 150), (255, 150, 220)],
    accent=(255, 255, 255),
)

CRT_AMBER = Palette(
    name="CRT Amber",
    background=(10, 5, 0),
    colors=[(40, 20, 0), (120, 60, 0), (200, 120, 10), (255, 180, 30)],
    accent=(255, 220, 100),
)

HOT_WHITE = Palette(
    name="Hot White",
    background=(0, 0, 0),
    colors=[(30, 30, 30), (100, 100, 100), (200, 200, 200), (255, 255, 255)],
    accent=(255, 255, 255),
)

MATRIX_GREEN = Palette(
    name="Matrix Green",
    background=(0, 5, 0),
    colors=[(0, 20, 0), (0, 80, 0), (0, 180, 0), (0, 255, 0)],
    accent=(150, 255, 150),
)

COOL_BLUE = Palette(
    name="Cool Blue",
    background=(0, 0, 10),
    colors=[(0, 20, 60), (0, 80, 160), (50, 150, 255), (150, 200, 255)],
    accent=(200, 230, 255),
)

EVENT_HORIZON = Palette(
    name="Event Horizon",
    background=(0, 0, 0),
    colors=[
        (20, 0, 40),       # Deep void purple
        (80, 0, 60),       # Dark accretion
        (200, 40, 0),      # Hot accretion orange
        (255, 200, 50),    # Superheated plasma
        (255, 255, 220),   # White-hot core
    ],
    accent=(255, 120, 0),  # Orange glow
)

ALL_PALETTES = [GAMEBOY, NEON_PINK, CRT_AMBER, HOT_WHITE, MATRIX_GREEN, COOL_BLUE, EVENT_HORIZON]
