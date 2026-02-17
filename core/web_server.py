"""
Chaos Visualizer -- Web Control Panel Server
Flask serves the static UI. WebSocket handles real-time bidirectional state sync.
Runs in a daemon thread so it doesn't block the pygame main loop.
"""

import asyncio
import json
import logging
import threading
import time
import webbrowser

import numpy as np

from flask import Flask, send_from_directory
import websockets
import websockets.asyncio.server

# Suppress Flask request logging
log = logging.getLogger('werkzeug')
log.setLevel(logging.WARNING)

# Module-level references set by start()
_shared_state = None
_patch_matrix = None
_trigger_bank = None
_modes = None
_presets = None
_palettes = None
_engine_ref = None

class _NumpyEncoder(json.JSONEncoder):
    """JSON encoder that handles numpy types."""
    def default(self, obj):
        if isinstance(obj, (np.integer,)):
            return int(obj)
        if isinstance(obj, (np.floating,)):
            return float(obj)
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        if isinstance(obj, np.bool_):
            return bool(obj)
        return super().default(obj)


def _dumps(obj):
    """JSON serialize with numpy support."""
    return json.dumps(obj, cls=_NumpyEncoder)


# WebSocket clients
_ws_clients = set()


def _create_flask_app(web_dir: str) -> Flask:
    """Create Flask app serving static files from web_dir."""
    app = Flask(__name__, static_folder=web_dir, static_url_path='')

    @app.route('/')
    def index():
        return send_from_directory(web_dir, 'index.html')

    @app.route('/<path:path>')
    def static_file(path):
        return send_from_directory(web_dir, path)

    return app


def _build_full_state() -> dict:
    """Build complete state snapshot for new WebSocket connections."""
    readouts = _shared_state.get_all_readouts() if _shared_state else {}
    params = _shared_state.get_all_params() if _shared_state else {}
    meta = _shared_state.get_mode_params_meta() if _shared_state else {}
    patches = _patch_matrix.get_all() if _patch_matrix else []
    triggers = _trigger_bank.get_values() if _trigger_bank else {}

    # Mode list
    mode_list = []
    if _modes:
        for name, info in _modes.items():
            mode_list.append({"name": name, "description": info.get("description", "")})

    # Preset list
    preset_list = []
    if _presets:
        for i, p in enumerate(_presets):
            preset_list.append({"index": i, "name": p.get("name", f"Preset {i+1}")})

    # Palette list
    palette_list = []
    if _palettes:
        for i, p in enumerate(_palettes):
            palette_list.append({"index": i, "name": p.name})

    # Operator list (from readouts)
    operators = {}
    for key, val in readouts.items():
        if key.startswith("op_"):
            operators[key[3:]] = val

    return {
        "type": "state",
        "params": params,
        "readouts": readouts,
        "meta": meta,
        "patches": patches,
        "triggers": triggers,
        "modes": mode_list,
        "presets": preset_list,
        "palettes": palette_list,
        "operators": operators,
        "current_mode": readouts.get("mode", ""),
        "current_palette": readouts.get("palette_idx", 0),
    }


async def _handle_ws_message(message: str):
    """Process a message from a WebSocket client."""
    try:
        data = json.loads(message)
    except json.JSONDecodeError:
        return

    msg_type = data.get("type", "")

    if msg_type == "param":
        key = data.get("key")
        value = data.get("value")
        if key is not None and value is not None:
            _shared_state.set_param(key, value)

    elif msg_type == "patch":
        source = data.get("source", "")
        target = data.get("target", "")
        amount = float(data.get("amount", 1.0))
        offset = float(data.get("offset", 0.0))
        if source and target and _patch_matrix:
            _patch_matrix.add(source, target, amount, offset)

    elif msg_type == "unpatch":
        source = data.get("source", "")
        target = data.get("target", "")
        if source and target and _patch_matrix:
            _patch_matrix.remove(source, target)

    elif msg_type == "trigger":
        pad = int(data.get("pad", 0))
        if _trigger_bank:
            _trigger_bank.trigger(pad)

    elif msg_type == "preset":
        idx = int(data.get("index", 0))
        if _shared_state:
            _shared_state.set_param("_load_preset", idx)

    elif msg_type == "mode":
        name = data.get("name", "")
        if _shared_state:
            _shared_state.set_param("_switch_mode", name)

    elif msg_type == "palette":
        idx = int(data.get("index", 0))
        if _shared_state:
            _shared_state.set_param("_switch_palette", idx)

    elif msg_type == "glitch":
        enabled = data.get("enabled")
        intensity = data.get("intensity")
        if enabled is not None and _shared_state:
            _shared_state.set_param("_glitch_enabled", bool(enabled))
        if intensity is not None and _shared_state:
            _shared_state.set_param("_glitch_intensity", float(intensity))

    elif msg_type == "sensitivity":
        value = data.get("value")
        if value is not None and _shared_state:
            _shared_state.set_param("_sensitivity", float(value))

    elif msg_type == "action":
        action = data.get("action", "")
        if _shared_state:
            _shared_state.set_param("_action", action)

    elif msg_type == "trigger_env":
        pad = int(data.get("pad", 0))
        attack = data.get("attack")
        hold = data.get("hold")
        release = data.get("release")
        if _trigger_bank:
            _trigger_bank.set_envelope(
                pad,
                attack_ms=float(attack) if attack is not None else None,
                hold_ms=float(hold) if hold is not None else None,
                release_ms=float(release) if release is not None else None,
            )


async def _ws_handler(websocket):
    """Handle a single WebSocket connection."""
    global _ws_clients
    _ws_clients.add(websocket)
    try:
        # Send full state on connect
        state = _build_full_state()
        await websocket.send(_dumps(state))

        # Listen for messages
        async for message in websocket:
            await _handle_ws_message(message)
    except websockets.exceptions.ConnectionClosed:
        pass
    finally:
        _ws_clients.discard(websocket)


async def _broadcast_readouts():
    """Push readout updates to all clients at ~15Hz."""
    global _ws_clients
    while True:
        await asyncio.sleep(1.0 / 15)
        if not _ws_clients or not _shared_state:
            continue

        readouts = _shared_state.get_all_readouts()
        params = _shared_state.get_all_params()
        meta = _shared_state.get_mode_params_meta()
        patches = _patch_matrix.get_all() if _patch_matrix else []
        triggers = _trigger_bank.get_values() if _trigger_bank else {}

        operators = {}
        for key, val in readouts.items():
            if key.startswith("op_"):
                operators[key[3:]] = val

        msg = _dumps({
            "type": "update",
            "readouts": readouts,
            "params": params,
            "meta": meta,
            "patches": patches,
            "triggers": triggers,
            "operators": operators,
            "current_mode": readouts.get("mode", ""),
            "current_palette": readouts.get("palette_idx", 0),
        })

        dead = set()
        for ws in _ws_clients.copy():
            try:
                await ws.send(msg)
            except (websockets.exceptions.ConnectionClosed, Exception):
                dead.add(ws)
        _ws_clients -= dead


def _run_ws_server(port: int):
    """Run the WebSocket server in its own event loop."""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    async def _serve():
        async with websockets.asyncio.server.serve(_ws_handler, "localhost", port):
            await _broadcast_readouts()

    loop.run_until_complete(_serve())


def _run_flask(app, port: int):
    """Run Flask in a thread."""
    app.run(host='0.0.0.0', port=port, debug=False, use_reloader=False)


def start(shared_state, patch_matrix, trigger_bank,
          modes, presets, palettes, engine=None,
          flask_port=5555, ws_port=5556, open_browser=True, web_dir=None):
    """Start the web control panel (Flask + WebSocket) in daemon threads.

    Args:
        shared_state: SharedState instance for param/readout exchange.
        patch_matrix: PatchMatrix instance.
        trigger_bank: TriggerBank instance.
        modes: Mode registry dict.
        presets: Preset list.
        palettes: ALL_PALETTES list.
        engine: Engine reference (optional).
        flask_port: HTTP port for Flask (default 5555).
        ws_port: WebSocket port (default 5556).
        open_browser: Auto-open browser on start.
        web_dir: Path to web/ directory with static files.
    """
    global _shared_state, _patch_matrix, _trigger_bank
    global _modes, _presets, _palettes, _engine_ref

    _shared_state = shared_state
    _patch_matrix = patch_matrix
    _trigger_bank = trigger_bank
    _modes = modes
    _presets = presets
    _palettes = palettes
    _engine_ref = engine

    if web_dir is None:
        import os
        web_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'web')

    # Flask thread
    app = _create_flask_app(web_dir)
    flask_thread = threading.Thread(
        target=_run_flask, args=(app, flask_port),
        daemon=True, name="chaos-flask"
    )
    flask_thread.start()

    # WebSocket thread
    ws_thread = threading.Thread(
        target=_run_ws_server, args=(ws_port,),
        daemon=True, name="chaos-ws"
    )
    ws_thread.start()

    if open_browser:
        # Small delay to let Flask start
        def _open():
            time.sleep(0.8)
            webbrowser.open(f'http://localhost:{flask_port}')
        threading.Thread(target=_open, daemon=True).start()

    return flask_thread, ws_thread
