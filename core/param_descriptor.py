"""
Chaos Visualizer -- Parameter Descriptor System
Declares mode parameters with type, range, and default values.
Used by web control panel to generate sliders/knobs dynamically.
"""

from dataclasses import dataclass
from typing import Any, List, Optional


@dataclass
class ParamDescriptor:
    """Describes a single controllable parameter for a visualizer mode.

    Args:
        name:       Internal key (e.g., "decay_rate").
        label:      Human-readable label for UI (e.g., "Decay Rate").
        min_val:    Minimum allowed value.
        max_val:    Maximum allowed value.
        default:    Default value on init.
        step:       Increment step for sliders.
        param_type: One of "float", "int", "bool", "choice".
        choices:    List of valid string values (only for param_type="choice").
    """
    name: str
    label: str
    min_val: float
    max_val: float
    default: float
    step: float
    param_type: str = "float"  # "float", "int", "bool", "choice"
    choices: Optional[List[str]] = None

    def clamp(self, value: Any) -> Any:
        """Clamp a value to this parameter's valid range."""
        if self.param_type == "bool":
            return bool(value)
        if self.param_type == "choice":
            if self.choices and value in self.choices:
                return value
            return self.default
        if self.param_type == "int":
            return int(max(self.min_val, min(self.max_val, round(value))))
        return max(self.min_val, min(self.max_val, float(value)))

    def to_dict(self) -> dict:
        """Serialize for JSON transport to web UI."""
        d = {
            "name": self.name,
            "label": self.label,
            "min": self.min_val,
            "max": self.max_val,
            "default": self.default,
            "step": self.step,
            "type": self.param_type,
        }
        if self.choices:
            d["choices"] = self.choices
        return d
