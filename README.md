# CYMATICS

**Live audio-reactive visualizer with retro Game Boy aesthetic.**

A sibling to [Entropic](https://github.com/nissimdirect/entropic) — where Entropic destroys video, Cymatics creates visuals from sound.

```
pip3 install sounddevice
python3 cymatics.py --fullscreen
```

---

## What It Does

Cymatics listens to live audio (mic, line-in, or virtual audio) and generates real-time visuals that respond to frequency, amplitude, and beat. Everything renders at retro resolutions (160x144 or 320x240) and upscales with nearest-neighbor for a chunky pixel look.

**4 Visual Modes:**

| Mode | What You See |
|------|-------------|
| **Spectrum** | FFT frequency bars, logarithmic scale, peak hold with decay |
| **Waveform** | Pioneer CDJ-style horizontal scroll, frequency-colored (blue=bass, red=highs) |
| **Oscilloscope** | XY Lissajous patterns + time-domain view, phosphor decay trail |
| **Particles** | Beat-spawned pixel rain with gravity, frequency-colored |

**Plus:**
- Glitch layer (scanlines, chromatic aberration, row shift, block corrupt)
- Beat-reactive destruction (glitch intensity tied to audio energy)
- 6 color palettes (Game Boy, Neon Pink, CRT Amber, Hot White, Matrix Green, Cool Blue)
- 6 presets mapped to keys 1-6

---

## Controls

| Key | Action |
|-----|--------|
| **1-6** | Select preset |
| **TAB** | Cycle modes |
| **G** | Toggle glitch layer |
| **P** | Cycle palettes |
| **F** | Toggle fullscreen |
| **UP/DOWN** | Glitch intensity |
| **LEFT/RIGHT** | Input sensitivity |
| **D** | Debug overlay (FPS) |
| **SPACE** | Panic reset (preset 1, glitch off) |
| **ESC** | Quit |

---

## Presets

| Key | Name | Mode | Palette | Resolution |
|-----|------|------|---------|------------|
| 1 | Game Boy Spectrum | Spectrum | Game Boy (4 greens) | 160x144 |
| 2 | Neon Waveform | Waveform | Neon Pink | 320x240 |
| 3 | Phosphor Scope | Oscilloscope | CRT Amber | 320x240 |
| 4 | Glitch Rain | Particles | Hot White | 320x240 |
| 5 | Matrix Flow | Waveform | Matrix Green | 160x144 |
| 6 | Total Destruction | Spectrum | Cool Blue | 320x240 |

---

## Tech Stack

| Component | Tool |
|-----------|------|
| Audio capture | sounddevice (PortAudio) |
| FFT / DSP | numpy + scipy |
| Beat detection | Custom energy threshold |
| Rendering | pygame 2.6 |
| Image processing | numpy via pygame.surfarray |

**Requires:** Python 3.10+, macOS/Linux/Windows

**Dependencies:** `pip3 install sounddevice numpy scipy pygame`

---

## Architecture

```
cymatics/
├── cymatics.py          # CLI entry point
├── requirements.txt
├── core/
│   ├── audio.py         # Audio capture, ring buffer, FFT, 8-band split, beat detect
│   ├── engine.py        # Render loop, mode dispatch, resolution upscale
│   └── palettes.py      # Color palettes
├── modes/
│   ├── spectrum.py      # FFT bars
│   ├── waveform.py      # Pioneer CDJ scrolling
│   ├── oscilloscope.py  # XY Lissajous + phosphor decay
│   └── particles.py     # Beat-spawned pixel rain
├── glitch/
│   ├── overlay.py       # Scanlines, chromatic aberration, vignette
│   └── destroy.py       # Beat-reactive: row shift, block corrupt, color bleed
└── presets/
    └── default.py       # 6 built-in presets
```

Mirrors Entropic's registry pattern: each mode is a dict entry with `render(surface, audio_data, palette)`.

---

## Audio-to-Visual Mapping

| Frequency Band | Hz Range | Drives |
|----------------|----------|--------|
| Sub-bass | 20-60 | Background pulse |
| Bass | 60-250 | Object scale, Y position |
| Low-mid | 250-500 | Color warmth |
| Mid | 500-2K | Rotation, complexity |
| Upper-mid | 2-4K | Brightness |
| Presence | 4-6K | Particle speed |
| Brilliance | 6-20K | Noise, sparkle |

---

## Usage

```bash
# Default (windowed, built-in mic)
python3 cymatics.py

# Fullscreen with specific audio device
python3 cymatics.py --fullscreen --device 2

# Start with a specific preset
python3 cymatics.py --preset 3

# List audio devices
python3 cymatics.py --list-devices
```

---

## Roadmap

**Phase 1 (MVP):** 4 modes, glitch layer, 6 presets, keyboard controls

**Phase 2:** Cymatics/Chladni physics mode, stereo vectorscope, MIDI controller mapping, preset save/load, recording mode (PNG sequence + FFmpeg), web UI

**Phase 3:** Syphon output (OBS/Resolume), video input + audio-reactive effects, GLSL shader pipeline, multi-display, projection mapping, Entropic integration

---

## Credits

Built by [nissimdirect](https://github.com/nissimdirect) / PopChaos Labs LLC

Part of the PopChaos creative tools ecosystem alongside Entropic.
