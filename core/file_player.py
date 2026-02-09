"""
Cymatics -- File Player
Load and play audio files while feeding the visualizer.
Supports WAV/FLAC/OGG via soundfile, MP3/AAC/etc via ffmpeg.
"""

import subprocess
import threading
import numpy as np
import sounddevice as sd

try:
    import soundfile as sf
    HAS_SOUNDFILE = True
except ImportError:
    HAS_SOUNDFILE = False


def load_audio(filepath: str, target_sr: int = 44100) -> tuple:
    """Load audio file to numpy array. Returns (samples, sample_rate).

    Tries soundfile first (WAV/FLAC/OGG), falls back to ffmpeg (MP3/AAC/etc).
    Output is always mono float32 at target_sr.
    """
    samples = None
    sr = target_sr

    # Try soundfile first (fast, native)
    if HAS_SOUNDFILE:
        try:
            data, sr = sf.read(filepath, dtype="float32", always_2d=True)
            # Mix to mono
            samples = np.mean(data, axis=1)
            if sr != target_sr:
                samples = _resample(samples, sr, target_sr)
                sr = target_sr
            return samples, sr
        except Exception:
            pass  # Fall through to ffmpeg

    # Fallback: ffmpeg decode to raw PCM
    try:
        cmd = [
            "ffmpeg", "-i", filepath,
            "-f", "f32le",        # Raw 32-bit float, little-endian
            "-acodec", "pcm_f32le",
            "-ar", str(target_sr),
            "-ac", "1",           # Mono
            "-v", "quiet",
            "pipe:1",
        ]
        result = subprocess.run(cmd, capture_output=True, timeout=30)
        if result.returncode == 0 and len(result.stdout) > 0:
            samples = np.frombuffer(result.stdout, dtype=np.float32)
            return samples, target_sr
    except Exception:
        pass

    raise RuntimeError(f"Cannot load audio file: {filepath}")


def _resample(samples: np.ndarray, orig_sr: int, target_sr: int) -> np.ndarray:
    """Simple linear resampling."""
    if orig_sr == target_sr:
        return samples
    ratio = target_sr / orig_sr
    new_len = int(len(samples) * ratio)
    indices = np.linspace(0, len(samples) - 1, new_len)
    return np.interp(indices, np.arange(len(samples)), samples).astype(np.float32)


class FilePlayer:
    """Play an audio file through speakers while feeding chunks to AudioAnalyzer."""

    def __init__(self, filepath: str, analyzer, loop: bool = False):
        self.filepath = filepath
        self.analyzer = analyzer
        self.loop = loop
        self.playing = False
        self.finished = False
        self._position = 0  # Current sample position
        self._samples = None
        self._sr = 44100
        self._thread = None
        self._output_stream = None

    def load(self):
        """Load the audio file into memory."""
        self._samples, self._sr = load_audio(self.filepath, self.analyzer.SAMPLE_RATE)
        duration = len(self._samples) / self._sr
        print(f"  Loaded: {self.filepath}")
        print(f"  Duration: {duration:.1f}s | Samples: {len(self._samples):,} | SR: {self._sr}Hz")

    def start(self):
        """Start playback in a background thread."""
        if self._samples is None:
            self.load()
        self.playing = True
        self.finished = False
        self._position = 0

        def _output_callback(outdata, frames, time, status):
            """sounddevice output callback — plays audio and feeds analyzer."""
            end = self._position + frames
            if end > len(self._samples):
                if self.loop:
                    # Wrap around
                    remaining = end - len(self._samples)
                    chunk = np.concatenate([
                        self._samples[self._position:],
                        self._samples[:remaining],
                    ])
                    self._position = remaining
                else:
                    # Pad with zeros, mark as finished
                    available = len(self._samples) - self._position
                    chunk = np.zeros(frames, dtype=np.float32)
                    if available > 0:
                        chunk[:available] = self._samples[self._position:self._position + available]
                    self._position = len(self._samples)
                    self.finished = True
                    self.playing = False
            else:
                chunk = self._samples[self._position:end]
                self._position = end

            # Send to speakers (mono -> both channels)
            outdata[:, 0] = chunk[:len(outdata)]
            if outdata.shape[1] > 1:
                outdata[:, 1] = chunk[:len(outdata)]

            # Feed to analyzer buffer (same as mic callback would)
            with self.analyzer._lock:
                n = min(len(chunk), self.analyzer.BUFFER_SIZE)
                self.analyzer._buffer = np.roll(self.analyzer._buffer, -n)
                self.analyzer._buffer[-n:] = chunk[-n:]

        self._output_stream = sd.OutputStream(
            samplerate=self._sr,
            channels=2,
            blocksize=512,
            callback=_output_callback,
        )
        self._output_stream.start()

    def stop(self):
        """Stop playback."""
        self.playing = False
        if self._output_stream:
            self._output_stream.stop()
            self._output_stream.close()
            self._output_stream = None

    @property
    def progress(self) -> float:
        """Playback progress 0.0-1.0."""
        if self._samples is None or len(self._samples) == 0:
            return 0.0
        return self._position / len(self._samples)

    @property
    def time_str(self) -> str:
        """Current position as mm:ss / mm:ss."""
        if self._samples is None:
            return "0:00 / 0:00"
        pos_s = self._position / self._sr
        total_s = len(self._samples) / self._sr
        return f"{int(pos_s//60)}:{int(pos_s%60):02d} / {int(total_s//60)}:{int(total_s%60):02d}"
