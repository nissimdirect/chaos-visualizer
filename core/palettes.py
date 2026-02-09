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


# --- The 12 built-in palettes ---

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

VHS_NTSC = Palette(
    name="VHS/NTSC",
    background=(15, 10, 20),
    colors=[
        (60, 20, 80),       # Tape haze purple
        (180, 40, 60),      # Bleeding red
        (220, 180, 50),     # Signal yellow
        (100, 200, 220),    # Scan line cyan
        (240, 240, 250),    # White burn
    ],
    accent=(220, 50, 80),   # VHS red bleed
)

TERMINAL = Palette(
    name="Terminal",
    background=(0, 0, 0),
    colors=[
        (0, 40, 0),         # Dim prompt
        (0, 120, 0),        # Command text
        (20, 200, 20),      # Active cursor
        (80, 255, 80),      # Highlighted
        (180, 255, 180),    # Bright flash
    ],
    accent=(0, 255, 0),     # Cursor green
)

THERMAL = Palette(
    name="Thermal/FLIR",
    background=(0, 0, 20),
    colors=[
        (0, 0, 80),         # Cold blue
        (80, 0, 160),       # Cool purple
        (200, 0, 80),       # Warm red
        (255, 150, 0),      # Hot orange
        (255, 255, 80),     # Hottest yellow
    ],
    accent=(255, 255, 255), # Peak white
)

C64 = Palette(
    name="C64",
    background=(64, 50, 133),   # C64 blue
    colors=[
        (0, 0, 0),          # Black
        (106, 80, 48),      # Brown
        (140, 140, 140),    # Light grey
        (108, 194, 108),    # Light green
        (134, 219, 245),    # Light blue
    ],
    accent=(255, 255, 255),
)

DEMOSCENE = Palette(
    name="Demoscene",
    background=(0, 0, 0),
    colors=[
        (0, 0, 40),         # Deep blue base
        (180, 0, 255),      # Ultraviolet
        (0, 200, 255),      # Cyan laser
        (255, 0, 128),      # Magenta
        (255, 255, 0),      # Electric yellow
        (255, 255, 255),    # Peak white
    ],
    accent=(0, 255, 255),   # Cyan accent
)

ALL_PALETTES = [
    GAMEBOY, NEON_PINK, CRT_AMBER, HOT_WHITE, MATRIX_GREEN, COOL_BLUE, EVENT_HORIZON,
    VHS_NTSC, TERMINAL, THERMAL, C64, DEMOSCENE,
]
