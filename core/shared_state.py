"""
Chaos Visualizer -- Thread-Safe State Bridge
Bridges the Flask/WebSocket thread and the pygame main thread.
Uses threading.Lock for safe cross-thread param/readout exchange.
"""

import threading
import time


class SharedState:
    """Thread-safe state bridge between web UI and pygame engine.

    Two data flows:
        UI -> Engine: params (slider values, mode switches, etc.)
        Engine -> UI: readouts (amplitude, beat, FPS, operator values)
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._params = {}           # UI -> engine (current values)
        self._dirty_params = {}     # Params changed since last engine read
        self._readouts = {}         # Engine -> UI (display values)
        self._mode_params_meta = {} # ParamDescriptor dicts for current mode
        self._last_update = 0.0

    # --- UI -> Engine ---

    def set_param(self, key: str, value) -> None:
        """Set a parameter from the UI side."""
        with self._lock:
            self._params[key] = value
            self._dirty_params[key] = value

    def get_param(self, key: str, default=None):
        """Read a parameter value (from either side)."""
        with self._lock:
            return self._params.get(key, default)

    def get_dirty_params(self) -> dict:
        """Return params changed since last call, then clear dirty set.
        Called by engine once per frame."""
        with self._lock:
            dirty = self._dirty_params.copy()
            self._dirty_params.clear()
            return dirty

    def set_params_bulk(self, params: dict) -> None:
        """Set multiple params at once (e.g., on preset load)."""
        with self._lock:
            self._params.update(params)
            self._dirty_params.update(params)

    # --- Engine -> UI ---

    def set_readout(self, key: str, value) -> None:
        """Set a readout value from the engine side."""
        with self._lock:
            self._readouts[key] = value
            self._last_update = time.time()

    def set_readouts_bulk(self, readouts: dict) -> None:
        """Set multiple readouts at once."""
        with self._lock:
            self._readouts.update(readouts)
            self._last_update = time.time()

    def get_all_readouts(self) -> dict:
        """Get all readout values (for WebSocket push to UI)."""
        with self._lock:
            return self._readouts.copy()

    def get_all_params(self) -> dict:
        """Get all current param values."""
        with self._lock:
            return self._params.copy()

    # --- Mode metadata ---

    def set_mode_params_meta(self, meta: dict) -> None:
        """Store ParamDescriptor dicts for the current mode (for UI generation)."""
        with self._lock:
            self._mode_params_meta = meta

    def get_mode_params_meta(self) -> dict:
        """Get ParamDescriptor metadata for current mode."""
        with self._lock:
            return self._mode_params_meta.copy()
