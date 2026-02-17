"""
Cymatics -- Audio Engine
Real-time audio capture, FFT analysis, 8-band frequency split, beat detection.
Uses sounddevice (PortAudio backend) for low-latency callback-driven capture.
"""

import threading
import numpy as np
import sounddevice as sd


class AudioAnalyzer:
    """Real-time audio analysis: capture -> ring buffer -> FFT -> bands -> beat."""

    SAMPLE_RATE = 44100
    BUFFER_SIZE = 2048  # ~46ms at 44100Hz, good FFT resolution
    CHANNELS = 1

    # 7 frequency bands (8 edges)
    BAND_EDGES = [20, 60, 250, 500, 2000, 4000, 6000, 20000]
    BAND_NAMES = ["sub_bass", "bass", "low_mid", "mid", "upper_mid", "presence", "brilliance"]

    def __init__(self, device=None, sensitivity=1.0):
        self.device = device
        self.sensitivity = max(0.1, min(5.0, float(sensitivity)))

        # Ring buffer for raw audio
        self._buffer = np.zeros(self.BUFFER_SIZE, dtype=np.float32)
        self._lock = threading.Lock()

        # Analysis results (updated each frame)
        self.amplitude = 0.0            # RMS amplitude (0-1)
        self.amplitude_smooth = 0.0     # Smoothed amplitude
        self.fft_magnitudes = np.zeros(self.BUFFER_SIZE // 2 + 1)
        self.bands = np.zeros(len(self.BAND_NAMES))  # 7 bands
        self.beat = False               # Beat detected this frame
        self.waveform = np.zeros(self.BUFFER_SIZE)  # Raw waveform

        # Beat detection state
        self._energy_history = np.zeros(43)  # ~1 second at 43 fps
        self._energy_idx = 0
        self._beat_cooldown = 0

        # Smoothing
        self._smooth_factor = 0.15  # EMA alpha
        self._band_smooth = np.zeros(len(self.BAND_NAMES))

        # Hann window for FFT
        self._window = np.hanning(self.BUFFER_SIZE).astype(np.float32)

        # Frequency bin mapping (precomputed)
        self._freq_bins = np.fft.rfftfreq(self.BUFFER_SIZE, 1.0 / self.SAMPLE_RATE)

        self._stream = None

    def _audio_callback(self, indata, frames, time, status):
        """sounddevice callback -- runs on audio thread."""
        # Silently handle xruns (status is truthy on error)
        with self._lock:
            mono = indata[:, 0] if indata.ndim > 1 else indata.flatten()
            n = min(len(mono), self.BUFFER_SIZE)
            self._buffer = np.roll(self._buffer, -n)
            self._buffer[-n:] = mono[:n]

    def start(self):
        """Start audio capture. Falls back to silent mode if device unavailable."""
        try:
            self._stream = sd.InputStream(
                device=self.device,
                channels=self.CHANNELS,
                samplerate=self.SAMPLE_RATE,
                blocksize=512,
                latency="low",
                callback=self._audio_callback,
            )
            self._stream.start()
        except Exception as e:
            print(f"  Audio device error: {e}")
            print("  Running in silent mode (no mic input). Grant Terminal mic access in")
            print("  System Settings > Privacy & Security > Microphone, then restart.")
            self._stream = None

    def stop(self):
        """Stop audio capture."""
        if self._stream:
            self._stream.stop()
            self._stream.close()
            self._stream = None

    def update(self):
        """Run analysis on current buffer. Call once per render frame."""
        with self._lock:
            samples = self._buffer.copy()

        # Apply sensitivity
        samples = samples * self.sensitivity

        # Waveform (raw)
        self.waveform = samples.copy()

        # RMS amplitude
        rms = np.sqrt(np.mean(samples ** 2))
        self.amplitude = min(1.0, rms * 4.0)  # Scale up for visibility
        self.amplitude_smooth += self._smooth_factor * (self.amplitude - self.amplitude_smooth)

        # FFT
        windowed = samples * self._window
        fft = np.fft.rfft(windowed)
        self.fft_magnitudes = np.abs(fft) / (self.BUFFER_SIZE / 2)

        # 7-band split
        for i in range(len(self.BAND_NAMES)):
            lo = self.BAND_EDGES[i]
            hi = self.BAND_EDGES[i + 1]
            mask = (self._freq_bins >= lo) & (self._freq_bins < hi)
            if np.any(mask):
                band_energy = np.mean(self.fft_magnitudes[mask])
            else:
                band_energy = 0.0
            # Smooth bands
            self._band_smooth[i] += self._smooth_factor * (band_energy - self._band_smooth[i])
            self.bands[i] = self._band_smooth[i]

        # Beat detection (energy-based)
        energy = np.sum(samples ** 2) / len(samples)
        self._energy_history[self._energy_idx] = energy
        self._energy_idx = (self._energy_idx + 1) % len(self._energy_history)
        avg_energy = np.mean(self._energy_history)

        self.beat = False
        if self._beat_cooldown > 0:
            self._beat_cooldown -= 1
        elif energy > avg_energy * 1.5 and energy > 0.001:
            self.beat = True
            self._beat_cooldown = 6  # ~140ms at 43fps, prevents double triggers
