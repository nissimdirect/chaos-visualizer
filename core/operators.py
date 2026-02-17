"""
Chaos Visualizer -- Audio-Reactive Operator System
Modular operator layer between audio analysis and visual parameters.

Architecture (inspired by TouchDesigner CHOPs, Resolume, VDMX):
    Audio Input -> AudioAnalyzer (existing) -> Operators -> Normalized 0-1 values -> Visual params

Operator categories:
    1. Analysis: Extract features from audio (envelope, onset, centroid, flux)
    2. Modulation: Shape signals (LFO, smoother, mapper, threshold)

All operators output normalized 0.0-1.0 values.
All operators are called once per render frame via update(audio).
"""

import math
import numpy as np


# ---------------------------------------------------------------------------
# Base class
# ---------------------------------------------------------------------------

class AudioOperator:
    """Base class for all audio-reactive operators."""

    def update(self, audio) -> float:
        """Process one frame of audio data. Return normalized value 0.0-1.0."""
        raise NotImplementedError

    def reset(self):
        """Reset operator state."""
        pass


# ---------------------------------------------------------------------------
# Analysis Operators
# ---------------------------------------------------------------------------

class EnvelopeFollower(AudioOperator):
    """Track audio amplitude with configurable attack/release.

    Fast attack catches transients, slow release gives smooth visual decay.
    Uses first-order IIR filter (one-pole lowpass) with separate coefficients
    for rising (attack) and falling (release) signals.

    Args:
        attack_ms:  Time to reach 63% of a step-up input (default 5ms).
        release_ms: Time to decay to 37% of a step-down input (default 150ms).
        fps:        Render frame rate for coefficient calculation.
    """

    def __init__(self, attack_ms=5.0, release_ms=150.0, fps=43):
        self.fps = fps
        self.value = 0.0
        self.set_times(attack_ms, release_ms)

    def set_times(self, attack_ms, release_ms):
        """Recalculate filter coefficients from millisecond times."""
        # Convert ms to per-frame coefficients
        # coefficient = 1 - e^(-1000 / (ms * fps))
        self._attack = 1.0 - math.exp(-1000.0 / (max(0.1, attack_ms) * self.fps))
        self._release = 1.0 - math.exp(-1000.0 / (max(0.1, release_ms) * self.fps))

    def update(self, audio) -> float:
        target = audio.amplitude
        if target > self.value:
            self.value += self._attack * (target - self.value)
        else:
            self.value += self._release * (target - self.value)
        return min(1.0, max(0.0, self.value))

    def reset(self):
        self.value = 0.0


class OnsetDetector(AudioOperator):
    """Detect transient onsets via spectral flux.

    Compares current FFT frame against previous frame. A large positive
    change in spectral energy indicates an onset (new note, hit, etc.).
    Uses adaptive threshold with hysteresis to prevent false triggers.

    Args:
        threshold:  Base sensitivity (lower = more triggers). Default 0.15.
        cooldown_frames: Minimum frames between triggers. Default 4 (~93ms).
    """

    def __init__(self, threshold=0.15, cooldown_frames=4):
        self.threshold = threshold
        self.cooldown_frames = cooldown_frames
        self._prev_fft = None
        self._cooldown = 0
        self._flux_history = np.zeros(20)
        self._flux_idx = 0
        self.onset = False
        self.value = 0.0  # Onset strength (0-1)

    def update(self, audio) -> float:
        fft = audio.fft_magnitudes
        self.onset = False

        if self._prev_fft is not None and len(fft) == len(self._prev_fft):
            # Half-wave rectified spectral flux (only count increases)
            diff = fft - self._prev_fft
            flux = float(np.sum(np.maximum(0, diff)))

            # Adaptive threshold: mean + threshold * std of recent flux
            self._flux_history[self._flux_idx] = flux
            self._flux_idx = (self._flux_idx + 1) % len(self._flux_history)
            mean_flux = np.mean(self._flux_history)
            std_flux = np.std(self._flux_history) + 1e-8

            adaptive_thresh = mean_flux + self.threshold * std_flux

            if self._cooldown > 0:
                self._cooldown -= 1
            elif flux > adaptive_thresh and flux > 0.01:
                self.onset = True
                self._cooldown = self.cooldown_frames

            # Normalized onset strength
            self.value = min(1.0, flux / (adaptive_thresh + 1e-8))
        else:
            self.value = 0.0

        self._prev_fft = fft.copy()
        return self.value if self.onset else 0.0

    def reset(self):
        self._prev_fft = None
        self._cooldown = 0
        self._flux_history[:] = 0
        self.onset = False
        self.value = 0.0


class SpectralCentroid(AudioOperator):
    """Track the spectral centroid ("brightness" of sound).

    The centroid is the weighted mean of frequencies, where magnitudes are
    the weights. Higher centroid = brighter/sharper sound.

    Output is normalized to 0-1 where 0 = sub-bass dominant, 1 = brilliance dominant.

    Args:
        smooth: EMA smoothing factor (0-1). Default 0.15.
        max_hz: Frequency ceiling for normalization. Default 10000 Hz.
    """

    def __init__(self, smooth=0.15, max_hz=10000.0):
        self.smooth = smooth
        self.max_hz = max_hz
        self.value = 0.0
        self.centroid_hz = 0.0

    def update(self, audio) -> float:
        fft = audio.fft_magnitudes
        if not hasattr(audio, '_freq_bins') or len(fft) < 2:
            return self.value

        freqs = audio._freq_bins
        total_mag = np.sum(fft) + 1e-10
        centroid = float(np.sum(freqs * fft) / total_mag)
        self.centroid_hz = centroid

        # Normalize to 0-1
        normalized = min(1.0, centroid / self.max_hz)

        # Smooth
        self.value += self.smooth * (normalized - self.value)
        return self.value

    def reset(self):
        self.value = 0.0
        self.centroid_hz = 0.0


class SpectralFlux(AudioOperator):
    """Track rate of spectral change (how "active" the sound is).

    High flux = rapidly changing spectrum (drums, transitions).
    Low flux = steady tone (pads, sustained notes).

    Args:
        smooth: EMA smoothing factor. Default 0.2.
    """

    def __init__(self, smooth=0.2):
        self.smooth = smooth
        self._prev_fft = None
        self.value = 0.0
        self.raw_flux = 0.0

    def update(self, audio) -> float:
        fft = audio.fft_magnitudes

        if self._prev_fft is not None and len(fft) == len(self._prev_fft):
            # L2 norm of difference
            diff = fft - self._prev_fft
            self.raw_flux = float(np.sqrt(np.sum(diff ** 2)))

            # Normalize (empirical scaling)
            normalized = min(1.0, self.raw_flux * 20.0)
            self.value += self.smooth * (normalized - self.value)
        else:
            self.value = 0.0

        self._prev_fft = fft.copy()
        return self.value

    def reset(self):
        self._prev_fft = None
        self.value = 0.0


class BandEnergy(AudioOperator):
    """Track energy in a specific frequency band.

    Wraps audio.bands with additional smoothing and normalization.

    Args:
        band_index: Index into audio.bands (0=sub_bass, 6=brilliance).
        smooth: EMA factor. Default 0.2.
        gain: Multiplier for output. Default 4.0.
    """

    def __init__(self, band_index=0, smooth=0.2, gain=4.0):
        self.band_index = band_index
        self.smooth = smooth
        self.gain = gain
        self.value = 0.0

    def update(self, audio) -> float:
        bands = audio.bands if hasattr(audio, 'bands') and audio.bands is not None else np.zeros(7)
        if self.band_index < len(bands):
            raw = float(bands[self.band_index]) * self.gain
        else:
            raw = 0.0
        raw = min(1.0, raw)
        self.value += self.smooth * (raw - self.value)
        return self.value

    def reset(self):
        self.value = 0.0


# ---------------------------------------------------------------------------
# Modulation Operators
# ---------------------------------------------------------------------------

class LFO(AudioOperator):
    """Low Frequency Oscillator for periodic parameter modulation.

    Generates cyclic waveforms at sub-audio rates (0.01 - 20 Hz).
    Independent of audio input — runs on its own clock.

    Args:
        rate_hz: Oscillation frequency in Hz. Default 1.0.
        waveform: One of 'sine', 'triangle', 'saw', 'square', 'random'. Default 'sine'.
        depth: Output range multiplier (0-1). Default 1.0.
        offset: Output center offset (0-1). Default 0.5.
        fps: Frame rate for phase increment. Default 43.
    """

    WAVEFORMS = ('sine', 'triangle', 'saw', 'square', 'random')

    def __init__(self, rate_hz=1.0, waveform='sine', depth=1.0, offset=0.5, fps=43):
        self.rate_hz = rate_hz
        self.waveform = waveform
        self.depth = depth
        self.offset = offset
        self.fps = fps
        self._phase = 0.0
        self._random_value = 0.5
        self._random_target = 0.5
        self._rng = np.random.RandomState()
        self.value = offset

    def update(self, audio=None) -> float:
        """LFO ignores audio input — runs on its own clock."""
        self._phase += self.rate_hz / self.fps
        self._phase %= 1.0  # Wrap to 0-1

        p = self._phase

        if self.waveform == 'sine':
            raw = math.sin(p * 2 * math.pi) * 0.5 + 0.5
        elif self.waveform == 'triangle':
            raw = 1.0 - abs(2.0 * p - 1.0)
        elif self.waveform == 'saw':
            raw = p
        elif self.waveform == 'square':
            raw = 1.0 if p < 0.5 else 0.0
        elif self.waveform == 'random':
            # S&H: new random value each cycle
            if self._phase < self.rate_hz / self.fps:
                self._random_target = self._rng.random()
            # Smooth toward target
            self._random_value += 0.1 * (self._random_target - self._random_value)
            raw = self._random_value
        else:
            raw = 0.5

        self.value = max(0.0, min(1.0, self.offset + (raw - 0.5) * self.depth))
        return self.value

    def reset(self):
        self._phase = 0.0
        self.value = self.offset


class Smoother(AudioOperator):
    """Smooth a noisy signal with configurable attack/release.

    Wraps another operator or raw value. Use to remove jitter from
    any audio-driven parameter.

    Args:
        source: Another AudioOperator to smooth, or None for manual input.
        attack_ms: Rise time in ms. Default 10.
        release_ms: Fall time in ms. Default 200.
        fps: Frame rate. Default 43.
    """

    def __init__(self, source=None, attack_ms=10.0, release_ms=200.0, fps=43):
        self.source = source
        self.value = 0.0
        fps = max(1, fps)
        self._attack = 1.0 - math.exp(-1000.0 / (max(0.1, attack_ms) * fps))
        self._release = 1.0 - math.exp(-1000.0 / (max(0.1, release_ms) * fps))

    def update(self, audio=None) -> float:
        if self.source is not None:
            target = self.source.update(audio)
        else:
            target = 0.0

        if target > self.value:
            self.value += self._attack * (target - self.value)
        else:
            self.value += self._release * (target - self.value)
        return max(0.0, min(1.0, self.value))

    def push(self, raw_value: float) -> float:
        """Manually push a value through the smoother (no source needed)."""
        target = raw_value
        if target > self.value:
            self.value += self._attack * (target - self.value)
        else:
            self.value += self._release * (target - self.value)
        return max(0.0, min(1.0, self.value))

    def reset(self):
        self.value = 0.0


class RangeMapper(AudioOperator):
    """Remap a source operator's output to a different range with curve shaping.

    Args:
        source: AudioOperator to remap.
        in_min, in_max: Input range (clipped). Default 0.0, 1.0.
        out_min, out_max: Output range. Default 0.0, 1.0.
        curve: 'linear', 'log', 'exp', 'scurve'. Default 'linear'.
    """

    def __init__(self, source, in_min=0.0, in_max=1.0, out_min=0.0, out_max=1.0, curve='linear'):
        self.source = source
        self.in_min = in_min
        self.in_max = in_max
        self.out_min = out_min
        self.out_max = out_max
        self.curve = curve
        self.value = out_min

    def update(self, audio=None) -> float:
        raw = self.source.update(audio)

        # Normalize to 0-1 within input range
        in_range = self.in_max - self.in_min
        if in_range < 1e-8:
            t = 0.0
        else:
            t = (raw - self.in_min) / in_range
        t = max(0.0, min(1.0, t))

        # Apply curve
        if self.curve == 'log':
            t = math.log1p(t * 9) / math.log(10)  # log10(1 + t*9)
        elif self.curve == 'exp':
            t = (math.pow(10, t) - 1) / 9.0
        elif self.curve == 'scurve':
            t = t * t * (3.0 - 2.0 * t)  # Smoothstep
        # 'linear' = no transform

        # Map to output range
        self.value = self.out_min + t * (self.out_max - self.out_min)
        return self.value

    def reset(self):
        self.value = self.out_min
        self.source.reset()


class SchmittTrigger(AudioOperator):
    """Hysteresis-based trigger to prevent flickering.

    Uses separate high/low thresholds. Signal must cross high_thresh
    to turn ON, then drop below low_thresh to turn OFF. Prevents
    rapid on/off switching when signal hovers near a threshold.

    Args:
        source: AudioOperator to threshold.
        high_thresh: Turn-on threshold. Default 0.6.
        low_thresh: Turn-off threshold. Default 0.3.
    """

    def __init__(self, source, high_thresh=0.6, low_thresh=0.3):
        self.source = source
        self.high_thresh = high_thresh
        self.low_thresh = low_thresh
        self.triggered = False
        self.value = 0.0

    def update(self, audio=None) -> float:
        raw = self.source.update(audio)

        if self.triggered:
            if raw < self.low_thresh:
                self.triggered = False
        else:
            if raw > self.high_thresh:
                self.triggered = True

        self.value = 1.0 if self.triggered else 0.0
        return self.value

    def reset(self):
        self.triggered = False
        self.value = 0.0
        self.source.reset()


class PeakHold(AudioOperator):
    """Hold peak values with configurable decay.

    Captures the maximum value and decays it over time.
    Useful for spectrum peak dots, flash effects, etc.

    Args:
        source: AudioOperator to track peaks of.
        decay_rate: Multiplied per frame (0.95 = slow, 0.8 = fast). Default 0.95.
    """

    def __init__(self, source, decay_rate=0.95):
        self.source = source
        self.decay_rate = decay_rate
        self.value = 0.0

    def update(self, audio=None) -> float:
        raw = self.source.update(audio)
        self.value = max(raw, self.value * self.decay_rate)
        return self.value

    def reset(self):
        self.value = 0.0
        self.source.reset()


class DeadZone(AudioOperator):
    """Zero output below a minimum threshold (ignore noise floor).

    Args:
        source: AudioOperator to gate.
        threshold: Values below this become 0. Default 0.05.
        rescale: If True, rescale remaining range to 0-1. Default True.
    """

    def __init__(self, source, threshold=0.05, rescale=True):
        self.source = source
        self.threshold = threshold
        self.rescale = rescale
        self.value = 0.0

    def update(self, audio=None) -> float:
        raw = self.source.update(audio)

        if raw < self.threshold:
            self.value = 0.0
        elif self.rescale:
            self.value = (raw - self.threshold) / (1.0 - self.threshold)
        else:
            self.value = raw
        return min(1.0, max(0.0, self.value))

    def reset(self):
        self.value = 0.0
        self.source.reset()


# ---------------------------------------------------------------------------
# Operator Chain (convenience)
# ---------------------------------------------------------------------------

class OperatorChain:
    """Run a dict of named operators, exposing their values as a namespace.

    Usage:
        chain = OperatorChain({
            "bass_env": EnvelopeFollower(attack_ms=2, release_ms=100),
            "brightness": SpectralCentroid(),
            "pulse": LFO(rate_hz=0.5, waveform='sine'),
            "onset": OnsetDetector(),
        })
        chain.update(audio)
        print(chain.bass_env)   # 0.0 - 1.0
        print(chain.onset)      # 0.0 - 1.0
    """

    def __init__(self, operators: dict):
        self._operators = operators
        # Initialize values
        for name in operators:
            setattr(self, name, 0.0)

    def update(self, audio):
        """Update all operators and expose their values as attributes."""
        for name, op in self._operators.items():
            val = op.update(audio)
            setattr(self, name, val)

    def reset(self):
        """Reset all operators."""
        for op in self._operators.values():
            op.reset()
        for name in self._operators:
            setattr(self, name, 0.0)

    def get(self, name: str) -> float:
        """Get operator value by name."""
        return getattr(self, name, 0.0)
