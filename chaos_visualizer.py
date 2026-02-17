"""
CHAOS VISUALIZER -- Live Audio-Reactive Visual Engine
A sibling to Entropic. Audio -> real-time visuals with retro aesthetic.

Usage:
    python3 chaos_visualizer.py                    # Windowed, default mic
    python3 chaos_visualizer.py --fullscreen       # Fullscreen
    python3 chaos_visualizer.py --device 2         # Specific audio device
    python3 chaos_visualizer.py --preset 7         # Start with Black Hole preset
    python3 chaos_visualizer.py --file song.mp3    # Visualize an audio file
    python3 chaos_visualizer.py --file song.wav --loop  # Loop file playback
    python3 chaos_visualizer.py --record output.mp4    # Record session to video
    python3 chaos_visualizer.py --list-devices         # List audio devices
    python3 chaos_visualizer.py --no-ui                # Disable web control panel
"""

import argparse
import os
import sys

import sounddevice as sd

from core.engine import Engine
from core.palettes import ALL_PALETTES
from modes.spectrum import SpectrumMode
from modes.waveform import WaveformMode
from modes.oscilloscope import OscilloscopeMode
from modes.particles import ParticleMode
from modes.blackhole import BlackHoleMode
from modes.lissajous import LissajousMode
from modes.chladni import ChladniMode
from modes.circular import CircularMode
from modes.ferrofluid import FerrofluidMode
from modes.rubenstube import RubensTubeMode
from modes.geometric import GeometricMode
from modes.reaction import ReactionDiffusionMode


# Mode registry (same pattern as Entropic's EFFECTS dict)
MODES = {
    "spectrum": {
        "fn": SpectrumMode,
        "instance": None,
        "description": "FFT frequency bars, logarithmic scale, peak hold",
    },
    "waveform": {
        "fn": WaveformMode,
        "instance": None,
        "description": "Pioneer CDJ-style scrolling waveform, frequency-colored",
    },
    "oscilloscope": {
        "fn": OscilloscopeMode,
        "instance": None,
        "description": "XY Lissajous + time-domain, phosphor decay trail",
    },
    "particles": {
        "fn": ParticleMode,
        "instance": None,
        "description": "Beat-spawned pixel rain with gravity, frequency-colored",
    },
    "blackhole": {
        "fn": BlackHoleMode,
        "instance": None,
        "description": "Gravitational singularity — particles orbit, accrete, and get consumed",
    },
    "lissajous": {
        "fn": LissajousMode,
        "instance": None,
        "description": "Pure XY Lissajous figures — audio drives frequency ratios and phase",
    },
    "chladni": {
        "fn": ChladniMode,
        "instance": None,
        "description": "Cymatics — Chladni plate standing wave patterns driven by audio frequency",
    },
    "circular": {
        "fn": CircularMode,
        "instance": None,
        "description": "Circular spectrum — radial FFT bars with peak hold, YouTube visualizer aesthetic",
    },
    "ferrofluid": {
        "fn": FerrofluidMode,
        "instance": None,
        "description": "Ferrofluid — magnetic particle blobs with spikes, audio-driven attraction",
    },
    "rubenstube": {
        "fn": RubensTubeMode,
        "instance": None,
        "description": "Ruben's Tube — standing wave flame heights from FFT frequency bands",
    },
    "geometric": {
        "fn": GeometricMode,
        "instance": None,
        "description": "Geometric — procedural polygons, spirals, starbursts driven by audio (Ganz Graf style)",
    },
    "reaction": {
        "fn": ReactionDiffusionMode,
        "instance": None,
        "description": "Reaction-Diffusion — Gray-Scott simulation with audio-controlled feed/kill rates",
    },
}

# 12 presets (keys 1-9, 0)
PRESETS = [
    {
        "name": "Game Boy Spectrum",
        "mode": "spectrum",
        "palette_idx": 0,
        "width": 160,
        "height": 144,
        "glitch": False,
        "glitch_intensity": 0.3,
    },
    {
        "name": "Neon Waveform",
        "mode": "waveform",
        "palette_idx": 1,
        "width": 320,
        "height": 240,
        "glitch": False,
        "glitch_intensity": 0.5,
    },
    {
        "name": "Phosphor Scope",
        "mode": "oscilloscope",
        "palette_idx": 2,
        "width": 320,
        "height": 240,
        "glitch": False,
        "glitch_intensity": 0.4,
    },
    {
        "name": "Glitch Rain",
        "mode": "particles",
        "palette_idx": 3,
        "width": 320,
        "height": 240,
        "glitch": True,
        "glitch_intensity": 0.8,
    },
    {
        "name": "Matrix Flow",
        "mode": "waveform",
        "palette_idx": 4,
        "width": 160,
        "height": 144,
        "glitch": False,
        "glitch_intensity": 0.5,
    },
    {
        "name": "Total Destruction",
        "mode": "spectrum",
        "palette_idx": 5,
        "width": 320,
        "height": 240,
        "glitch": True,
        "glitch_intensity": 1.0,
    },
    {
        "name": "Event Horizon",
        "mode": "blackhole",
        "palette_idx": 6,
        "width": 320,
        "height": 240,
        "glitch": True,
        "glitch_intensity": 0.6,
    },
    {
        "name": "VHS Glitch",
        "mode": "spectrum",
        "palette_idx": 7,
        "width": 320,
        "height": 240,
        "glitch": True,
        "glitch_intensity": 0.9,
    },
    {
        "name": "Terminal Rain",
        "mode": "particles",
        "palette_idx": 8,
        "width": 160,
        "height": 144,
        "glitch": False,
        "glitch_intensity": 0.3,
    },
    {
        "name": "Thermal Vision",
        "mode": "oscilloscope",
        "palette_idx": 9,
        "width": 320,
        "height": 240,
        "glitch": False,
        "glitch_intensity": 0.4,
    },
    {
        "name": "C64 Flow",
        "mode": "waveform",
        "palette_idx": 10,
        "width": 160,
        "height": 144,
        "glitch": False,
        "glitch_intensity": 0.3,
    },
    {
        "name": "Demoscene Hole",
        "mode": "blackhole",
        "palette_idx": 11,
        "width": 320,
        "height": 240,
        "glitch": True,
        "glitch_intensity": 0.7,
    },
    {
        "name": "Cymatics Plate",
        "mode": "chladni",
        "palette_idx": 2,
        "width": 320,
        "height": 240,
        "glitch": False,
        "glitch_intensity": 0.3,
    },
    {
        "name": "Neon Ring",
        "mode": "circular",
        "palette_idx": 1,
        "width": 320,
        "height": 240,
        "glitch": False,
        "glitch_intensity": 0.4,
    },
    {
        "name": "Thermal Cymatics",
        "mode": "chladni",
        "palette_idx": 9,
        "width": 320,
        "height": 240,
        "glitch": True,
        "glitch_intensity": 0.5,
    },
    {
        "name": "Matrix Ring",
        "mode": "circular",
        "palette_idx": 4,
        "width": 160,
        "height": 144,
        "glitch": False,
        "glitch_intensity": 0.3,
    },
    {
        "name": "Magnetic Blob",
        "mode": "ferrofluid",
        "palette_idx": 6,
        "width": 320,
        "height": 240,
        "glitch": False,
        "glitch_intensity": 0.3,
    },
    {
        "name": "Fire Tube",
        "mode": "rubenstube",
        "palette_idx": 9,
        "width": 320,
        "height": 240,
        "glitch": False,
        "glitch_intensity": 0.2,
    },
    {
        "name": "Ganz Graf",
        "mode": "geometric",
        "palette_idx": 11,
        "width": 320,
        "height": 240,
        "glitch": False,
        "glitch_intensity": 0.4,
    },
    {
        "name": "Living Coral",
        "mode": "reaction",
        "palette_idx": 1,
        "width": 160,
        "height": 144,
        "glitch": False,
        "glitch_intensity": 0.3,
    },
]


def validate_record_path(path):
    """Validate that a recording output path resolves under the user's home directory.
    Prevents path traversal attacks (e.g., --record /etc/crontab).
    Returns the resolved absolute path or exits with error."""
    home = os.path.expanduser("~")
    resolved = os.path.realpath(os.path.expanduser(path))
    if not resolved.startswith(home + os.sep) and resolved != home:
        print(f"Error: Recording path must be under your home directory (~/).")
        print(f"  Resolved: {resolved}")
        print(f"  Home:     {home}")
        sys.exit(1)
    # Ensure parent directory exists
    parent = os.path.dirname(resolved)
    if not os.path.isdir(parent):
        print(f"Error: Parent directory does not exist: {parent}")
        sys.exit(1)
    return resolved


def list_devices():
    """Print available audio devices."""
    print("\nAudio Devices:")
    print("-" * 60)
    devices = sd.query_devices()
    default_in = sd.default.device[0]
    for i, d in enumerate(devices):
        direction = ""
        if d["max_input_channels"] > 0:
            direction += f"IN({d['max_input_channels']})"
        if d["max_output_channels"] > 0:
            if direction:
                direction += " "
            direction += f"OUT({d['max_output_channels']})"
        marker = ">" if i == default_in else " "
        print(f"  {marker} [{i}] {d['name']}  {direction}  {d['default_samplerate']:.0f}Hz")
    print(f"\n  Default input: [{default_in}]")
    print()


def main():
    parser = argparse.ArgumentParser(
        description="CHAOS VISUALIZER -- Live audio-reactive visual engine",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--fullscreen", "-f", action="store_true", help="Start in fullscreen")
    parser.add_argument("--device", "-d", type=int, default=None, help="Audio input device index")
    parser.add_argument("--preset", "-p", type=int, default=1, choices=range(1, 21),
                        help="Starting preset 1-20 (default: 1)")
    parser.add_argument("--sensitivity", "-s", type=float, default=1.0,
                        help="Input sensitivity 0.1-5.0 (default: 1.0)")
    parser.add_argument("--file", type=str, default=None,
                        help="Audio file to visualize (WAV, MP3, FLAC, OGG, AAC)")
    parser.add_argument("--loop", action="store_true",
                        help="Loop audio file playback")
    parser.add_argument("--record", "-r", type=str, default=None,
                        help="Record output to video file (e.g., --record output.mp4)")
    parser.add_argument("--list-devices", "-l", action="store_true",
                        help="List audio devices and exit")
    parser.add_argument("--midi", "-m", action="store_true",
                        help="Enable MIDI controller input (auto-detect)")
    parser.add_argument("--midi-device", type=int, default=None,
                        help="Specific MIDI input device index")
    parser.add_argument("--midi-learn", action="store_true",
                        help="Print raw MIDI messages (for mapping)")
    parser.add_argument("--list-midi", action="store_true",
                        help="List MIDI devices and exit")
    parser.add_argument("--no-ui", action="store_true",
                        help="Disable web control panel (keyboard-only mode)")

    args = parser.parse_args()

    if args.list_midi:
        from core.midi import MidiController
        MidiController.list_devices()
        sys.exit(0)

    if args.list_devices:
        list_devices()
        sys.exit(0)

    # Instantiate modes
    for name, mode in MODES.items():
        mode["instance"] = mode["fn"]()

    preset = PRESETS[args.preset - 1]

    # File playback setup
    file_player = None
    if args.file:
        import os
        if not os.path.isfile(args.file):
            print(f"Error: File not found: {args.file}")
            sys.exit(1)
        from core.file_player import FilePlayer
        from core.audio import AudioAnalyzer
        # Create analyzer for file player to feed
        analyzer = AudioAnalyzer(sensitivity=args.sensitivity)
        file_player = FilePlayer(args.file, analyzer, loop=args.loop)
        file_player.load()

    # Validate recording path if specified
    if args.record:
        args.record = validate_record_path(args.record)

    # MIDI controller setup
    midi_controller = None
    if args.midi or args.midi_device is not None or args.midi_learn:
        from core.midi import MidiController
        midi_controller = MidiController(
            device_id=args.midi_device,
            learn=args.midi_learn,
        )

    # Web control panel setup
    shared_state = None
    patch_matrix = None
    trigger_bank = None
    global_ops = None

    if not args.no_ui:
        from core.shared_state import SharedState
        from core.patch_matrix import PatchMatrix, TriggerBank
        from core.operators import (
            OperatorChain, EnvelopeFollower, OnsetDetector,
            SpectralCentroid, SpectralFlux, BandEnergy, LFO,
        )

        shared_state = SharedState()
        patch_matrix = PatchMatrix()
        trigger_bank = TriggerBank()

        # Global operator chain (always-running, independent of mode)
        global_ops = OperatorChain({
            "envelope": EnvelopeFollower(attack_ms=5, release_ms=150),
            "onset": OnsetDetector(threshold=0.15),
            "centroid": SpectralCentroid(smooth=0.15),
            "flux": SpectralFlux(smooth=0.2),
            "sub_bass": BandEnergy(band_index=0),
            "bass": BandEnergy(band_index=1),
            "low_mid": BandEnergy(band_index=2),
            "mid": BandEnergy(band_index=3),
            "upper_mid": BandEnergy(band_index=4),
            "presence": BandEnergy(band_index=5),
            "brilliance": BandEnergy(band_index=6),
            "lfo_1": LFO(rate_hz=1.0, waveform='sine'),
            "lfo_2": LFO(rate_hz=0.25, waveform='triangle'),
        })

    # Run engine
    engine = Engine(
        modes=MODES,
        presets=PRESETS,
        fullscreen=args.fullscreen,
        device=args.device,
        start_preset=args.preset - 1,
        sensitivity=args.sensitivity,
        file_player=file_player,
        record_path=args.record,
        midi_controller=midi_controller,
        shared_state=shared_state,
        patch_matrix=patch_matrix,
        trigger_bank=trigger_bank,
        global_ops=global_ops,
    )

    # If file mode, share the analyzer
    if file_player:
        engine.audio = file_player.analyzer

    # Start web control panel (after engine created, before run)
    if not args.no_ui and shared_state:
        from core import web_server
        web_server.start(
            shared_state=shared_state,
            patch_matrix=patch_matrix,
            trigger_bank=trigger_bank,
            modes=MODES,
            presets=PRESETS,
            palettes=ALL_PALETTES,
            engine=engine,
        )

    source = f"File: {args.file}" if args.file else f"Device: {args.device or 'default'}"
    print("CHAOS VISUALIZER -- Press D for debug, E for exhibition, R to record, ESC to quit")
    print(f"  Mode: {preset['mode']} | Palette: {ALL_PALETTES[preset['palette_idx']].name}")
    print(f"  {source} | Sensitivity: {args.sensitivity}x")
    if midi_controller:
        print(f"  MIDI: {'learn mode' if args.midi_learn else 'enabled'}")
    if args.record:
        print(f"  Recording to: {args.record}")
    if not args.no_ui:
        print(f"  Web UI: http://localhost:5555")

    try:
        engine.run()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
