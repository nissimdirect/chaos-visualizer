"""
Chaos Visualizer -- MIDI Controller Input
Maps MIDI CC (knobs/faders) and notes (pads/keys) to engine parameters.
Uses python-rtmidi for cross-platform MIDI input.

Default mapping (works with most controllers):
  CC 1  -> Sensitivity (0.1-5.0)
  CC 2  -> Glitch Intensity (0.0-1.0)
  CC 3  -> Glitch toggle (>64 = on)
  CC 4  -> Palette select (0-11)
  CC 5  -> Exhibition toggle (>64 = on)
  CC 7  -> Sensitivity (alt — standard volume)
  CC 71 -> Glitch Intensity (alt — filter resonance on Akai)
  CC 74 -> Sensitivity (alt — filter cutoff on Akai)

  Notes 0-11   -> Presets 1-12
  Notes 12-17  -> Modes
  Notes 36-47  -> Presets 1-12 (Launchpad grid)
  Notes 48-53  -> Modes (Launchpad grid)
  Note 20      -> Glitch toggle
  Note 21      -> Recording toggle
  Note 22      -> Exhibition toggle
  Note 23      -> Debug toggle
  Note 24      -> Panic reset

Use --midi-learn to see what your controller sends, then edit
the CC_MAP and NOTE_MAP dicts below to customize.
"""

import rtmidi


# CC number -> (parameter_name, min_value, max_value)
CC_MAP = {
    1:  ("sensitivity", 0.1, 5.0),
    2:  ("glitch_intensity", 0.0, 1.0),
    3:  ("glitch_toggle", 0, 1),
    4:  ("palette_select", 0, 11),
    5:  ("exhibition_toggle", 0, 1),
    7:  ("sensitivity", 0.1, 5.0),
    71: ("glitch_intensity", 0.0, 1.0),
    74: ("sensitivity", 0.1, 5.0),
}

# Note number -> (action, value)
NOTE_MAP = {
    # Presets (low notes)
    0: ("preset", 0), 1: ("preset", 1), 2: ("preset", 2), 3: ("preset", 3),
    4: ("preset", 4), 5: ("preset", 5), 6: ("preset", 6), 7: ("preset", 7),
    8: ("preset", 8), 9: ("preset", 9), 10: ("preset", 10), 11: ("preset", 11),
    # Modes
    12: ("mode", 0), 13: ("mode", 1), 14: ("mode", 2),
    15: ("mode", 3), 16: ("mode", 4), 17: ("mode", 5),
    # Actions
    20: ("glitch_toggle", None),
    21: ("recording_toggle", None),
    22: ("exhibition_toggle", None),
    23: ("debug_toggle", None),
    24: ("panic", None),
    # Launchpad grid (notes 36+)
    36: ("preset", 0), 37: ("preset", 1), 38: ("preset", 2), 39: ("preset", 3),
    40: ("preset", 4), 41: ("preset", 5), 42: ("preset", 6), 43: ("preset", 7),
    44: ("preset", 8), 45: ("preset", 9), 46: ("preset", 10), 47: ("preset", 11),
    48: ("mode", 0), 49: ("mode", 1), 50: ("mode", 2),
    51: ("mode", 3), 52: ("mode", 4), 53: ("mode", 5),
}


class MidiController:
    """Reads MIDI input and maps to engine parameters."""

    def __init__(self, device_id=None, learn=False):
        self.device_id = device_id
        self.learn = learn
        self._midi_in = None
        self._available = False

    def start(self):
        """Open MIDI input port."""
        self._midi_in = rtmidi.MidiIn()
        ports = self._midi_in.get_ports()

        if not ports:
            if self.device_id is not None:
                print("  MIDI: No devices found")
            return

        if self.device_id is not None:
            if self.device_id >= len(ports):
                print(f"  MIDI: Device {self.device_id} not found (max: {len(ports) - 1})")
                return
            self._midi_in.open_port(self.device_id)
            print(f"  MIDI: Opened [{self.device_id}] {ports[self.device_id]}")
        else:
            # Auto-detect: open first available port
            self._midi_in.open_port(0)
            print(f"  MIDI: Auto-detected [0] {ports[0]}")
            self.device_id = 0

        self._available = True

    def stop(self):
        """Close MIDI input."""
        if self._midi_in:
            self._midi_in.close_port()
            del self._midi_in
            self._midi_in = None
        self._available = False

    def poll(self):
        """Read all pending MIDI events. Returns list of action dicts."""
        if not self._available or not self._midi_in:
            return []

        actions = []

        while True:
            msg = self._midi_in.get_message()
            if msg is None:
                break

            data, delta_time = msg
            if len(data) < 2:
                continue

            status = data[0] & 0xF0
            channel = data[0] & 0x0F
            d1 = data[1]
            d2 = data[2] if len(data) > 2 else 0

            if self.learn:
                status_name = {
                    0x80: "NoteOff", 0x90: "NoteOn", 0xB0: "CC",
                    0xC0: "PgmChg", 0xE0: "PitchBend",
                }.get(status, f"0x{status:02X}")
                print(f"  MIDI-LEARN: {status_name} ch={channel} "
                      f"d1={d1} d2={d2}")

            # Note On (velocity > 0)
            if status == 0x90 and d2 > 0:
                if d1 in NOTE_MAP:
                    action, value = NOTE_MAP[d1]
                    actions.append({
                        "type": "note",
                        "action": action,
                        "value": value,
                    })

            # CC (Control Change)
            elif status == 0xB0:
                if d1 in CC_MAP:
                    param, vmin, vmax = CC_MAP[d1]
                    if param.endswith("_toggle"):
                        scaled = 1.0 if d2 > 64 else 0.0
                    else:
                        scaled = vmin + (d2 / 127.0) * (vmax - vmin)
                    actions.append({
                        "type": "cc",
                        "param": param,
                        "value": scaled,
                    })

        return actions

    @staticmethod
    def list_devices():
        """Print available MIDI input devices."""
        midi_in = rtmidi.MidiIn()
        ports = midi_in.get_ports()
        if not ports:
            print("\n  No MIDI input devices found.")
            del midi_in
            return

        print("\nMIDI Input Devices:")
        print("-" * 60)
        for i, name in enumerate(ports):
            print(f"  [{i}] {name}")
        print()
        del midi_in
