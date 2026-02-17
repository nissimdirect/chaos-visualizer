"""
Chaos Visualizer -- Patch Matrix & Trigger Bank
Routes operator outputs to mode parameters via virtual patch cables.
Trigger pads provide AHR envelopes as additional patchable sources.
"""

import math
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class PatchConnection:
    """A virtual patch cable connecting an operator output to a mode parameter.

    Args:
        source_op:    Name of the source operator (e.g., "bass_energy").
        target_param: Name of the target mode parameter (e.g., "attraction").
        amount:       Modulation depth (-1.0 to 1.0). Negative = inverted.
        offset:       Added to the scaled operator value before applying.
    """
    source_op: str
    target_param: str
    amount: float = 1.0
    offset: float = 0.0

    def to_dict(self) -> dict:
        return {
            "source": self.source_op,
            "target": self.target_param,
            "amount": self.amount,
            "offset": self.offset,
        }


class PatchMatrix:
    """Collection of patch cables. Applies operator values to mode parameters."""

    def __init__(self):
        self._patches: List[PatchConnection] = []

    def add(self, source_op: str, target_param: str,
            amount: float = 1.0, offset: float = 0.0) -> None:
        """Add or update a patch cable."""
        # Update existing if same source->target pair exists
        for p in self._patches:
            if p.source_op == source_op and p.target_param == target_param:
                p.amount = amount
                p.offset = offset
                return
        self._patches.append(PatchConnection(source_op, target_param, amount, offset))

    def remove(self, source_op: str, target_param: str) -> bool:
        """Remove a patch cable. Returns True if found and removed."""
        for i, p in enumerate(self._patches):
            if p.source_op == source_op and p.target_param == target_param:
                self._patches.pop(i)
                return True
        return False

    def clear(self) -> None:
        """Remove all patch cables."""
        self._patches.clear()

    def apply(self, operator_values: Dict[str, float],
              mode_params: dict, param_descriptors: dict) -> None:
        """Apply all patch cables: read operator values, modulate mode params.

        Modulation is additive: param += operator_value * amount + offset
        Result is clamped to the parameter's valid range.

        Args:
            operator_values: Dict of operator name -> current value (0-1).
            mode_params:     The mode's self.params dict (modified in-place).
            param_descriptors: The mode's PARAMS dict (ParamDescriptor objects).
        """
        for patch in self._patches:
            op_val = operator_values.get(patch.source_op, 0.0)
            if patch.target_param not in mode_params:
                continue

            descriptor = param_descriptors.get(patch.target_param)
            if descriptor is None:
                continue

            # Scale operator (0-1) to parameter range, apply amount and offset
            param_range = descriptor.max_val - descriptor.min_val
            modulation = op_val * patch.amount * param_range + patch.offset

            # Add modulation to current param value
            new_val = mode_params[patch.target_param] + modulation
            mode_params[patch.target_param] = descriptor.clamp(new_val)

    def get_all(self) -> List[dict]:
        """Get all patches as serializable dicts."""
        return [p.to_dict() for p in self._patches]

    def __len__(self) -> int:
        return len(self._patches)


class TriggerEnvelope:
    """AHR (Attack-Hold-Release) envelope for trigger pads.

    Fires on trigger(), outputs 0-1 value that rises to 1.0 (attack),
    holds at 1.0 (hold), then decays back to 0.0 (release).
    """

    def __init__(self, attack_ms: float = 10.0, hold_ms: float = 50.0,
                 release_ms: float = 300.0, fps: float = 43.0):
        self.fps = fps
        self.attack_frames = max(1, int(attack_ms * fps / 1000.0))
        self.hold_frames = max(0, int(hold_ms * fps / 1000.0))
        self.release_frames = max(1, int(release_ms * fps / 1000.0))
        self.value = 0.0
        self._phase = "idle"  # idle, attack, hold, release
        self._frame = 0

    def trigger(self) -> None:
        """Fire the envelope."""
        self._phase = "attack"
        self._frame = 0

    def update(self) -> float:
        """Advance one frame. Returns current envelope value 0-1."""
        if self._phase == "idle":
            self.value = 0.0
            return 0.0

        self._frame += 1

        if self._phase == "attack":
            progress = min(1.0, self._frame / self.attack_frames)
            self.value = progress
            if self._frame >= self.attack_frames:
                self._phase = "hold"
                self._frame = 0

        elif self._phase == "hold":
            self.value = 1.0
            if self._frame >= self.hold_frames:
                self._phase = "release"
                self._frame = 0

        elif self._phase == "release":
            progress = min(1.0, self._frame / self.release_frames)
            self.value = 1.0 - progress
            if self._frame >= self.release_frames:
                self._phase = "idle"
                self.value = 0.0

        return self.value


class TriggerBank:
    """Bank of 8 trigger pads, each with an AHR envelope.
    Trigger pads are patchable sources (like operators)."""

    NUM_PADS = 8

    def __init__(self, fps: float = 43.0):
        self.pads = [
            TriggerEnvelope(attack_ms=10, hold_ms=50, release_ms=300, fps=fps)
            for _ in range(self.NUM_PADS)
        ]

    def trigger(self, pad_index: int) -> None:
        """Fire a trigger pad."""
        if 0 <= pad_index < self.NUM_PADS:
            self.pads[pad_index].trigger()

    def update(self) -> Dict[str, float]:
        """Update all envelopes. Returns dict of trigger_0..trigger_7 values."""
        values = {}
        for i, pad in enumerate(self.pads):
            values[f"trigger_{i}"] = pad.update()
        return values

    def set_envelope(self, pad_index: int, attack_ms: float = None,
                     hold_ms: float = None, release_ms: float = None) -> None:
        """Update envelope times for a specific pad."""
        if 0 <= pad_index < self.NUM_PADS:
            pad = self.pads[pad_index]
            if attack_ms is not None:
                pad.attack_frames = max(1, int(attack_ms * pad.fps / 1000.0))
            if hold_ms is not None:
                pad.hold_frames = max(0, int(hold_ms * pad.fps / 1000.0))
            if release_ms is not None:
                pad.release_frames = max(1, int(release_ms * pad.fps / 1000.0))

    def get_values(self) -> Dict[str, float]:
        """Get current values without updating (for readout)."""
        return {f"trigger_{i}": pad.value for i, pad in enumerate(self.pads)}
