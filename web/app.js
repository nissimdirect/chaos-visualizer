/**
 * CHAOS VISUALIZER -- Web Control Panel
 * WebSocket client, parameter controls, patch cable rendering.
 */

const WS_PORT = 5556;
const RECONNECT_DELAY = 2000;

let ws = null;
let state = {
    params: {},
    readouts: {},
    meta: {},
    patches: [],
    triggers: {},
    operators: {},
    modes: [],
    presets: [],
    palettes: [],
    current_mode: '',
    current_palette: 0,
};

// Patch cable drawing state
let patchDrag = null; // { source: string, startX, startY }
const CABLE_COLORS = [
    '#ff3366', '#00ccff', '#33ff66', '#ffcc33',
    '#ff66cc', '#66ffcc', '#cc66ff', '#ffff66',
];

// ---- WebSocket ----

function connect() {
    const statusEl = document.getElementById('connection-status');
    statusEl.textContent = 'Connecting...';
    statusEl.className = '';

    ws = new WebSocket(`ws://localhost:${WS_PORT}`);

    ws.onopen = () => {
        statusEl.textContent = 'Connected';
        statusEl.className = 'connected';
    };

    ws.onclose = () => {
        statusEl.textContent = 'Disconnected';
        statusEl.className = 'error';
        setTimeout(connect, RECONNECT_DELAY);
    };

    ws.onerror = () => {
        statusEl.textContent = 'Error';
        statusEl.className = 'error';
    };

    ws.onmessage = (event) => {
        try {
            const data = JSON.parse(event.data);
            handleMessage(data);
        } catch (e) {
            console.error('Parse error:', e);
        }
    };
}

function send(msg) {
    if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify(msg));
    }
}

// ---- Message handling ----

function handleMessage(data) {
    if (data.type === 'state' || data.type === 'update') {
        // Merge state
        if (data.readouts) state.readouts = data.readouts;
        if (data.operators) state.operators = data.operators;
        if (data.patches) state.patches = data.patches;
        if (data.triggers) state.triggers = data.triggers;
        if (data.current_mode !== undefined) state.current_mode = data.current_mode;
        if (data.current_palette !== undefined) state.current_palette = data.current_palette;

        // On full state, also update selectors
        if (data.type === 'state') {
            if (data.modes) state.modes = data.modes;
            if (data.presets) state.presets = data.presets;
            if (data.palettes) state.palettes = data.palettes;
            buildModeSelector();
            buildPresetSelector();
            buildPaletteSelector();
        }

        // Update params from server (avoid fighting with local changes)
        if (data.params) {
            state.params = data.params;
        }

        // Update meta (param descriptors) and rebuild if mode changed
        if (data.meta) {
            const metaChanged = JSON.stringify(data.meta) !== JSON.stringify(state.meta);
            state.meta = data.meta;
            if (metaChanged || data.type === 'state') {
                buildParamControls();
            }
        }

        updateReadouts();
        updateOperators();
        updatePatchCables();
        updateTriggerPads();

        // Sync selectors
        const modeSelect = document.getElementById('mode-select');
        if (modeSelect && state.current_mode && modeSelect.value !== state.current_mode) {
            modeSelect.value = state.current_mode;
        }
        const palSelect = document.getElementById('palette-select');
        if (palSelect && state.current_palette !== undefined) {
            palSelect.value = state.current_palette;
        }
    }
}

// ---- Build UI ----

function buildModeSelector() {
    const sel = document.getElementById('mode-select');
    sel.innerHTML = '';
    state.modes.forEach(m => {
        const opt = document.createElement('option');
        opt.value = m.name;
        opt.textContent = m.name;
        opt.title = m.description || '';
        sel.appendChild(opt);
    });
    sel.value = state.current_mode;
    sel.onchange = () => send({ type: 'mode', name: sel.value });
}

function buildPresetSelector() {
    const sel = document.getElementById('preset-select');
    sel.innerHTML = '';
    state.presets.forEach(p => {
        const opt = document.createElement('option');
        opt.value = p.index;
        opt.textContent = `${p.index + 1}. ${p.name}`;
        sel.appendChild(opt);
    });
    sel.onchange = () => send({ type: 'preset', index: parseInt(sel.value) });
}

function buildPaletteSelector() {
    const sel = document.getElementById('palette-select');
    sel.innerHTML = '';
    state.palettes.forEach(p => {
        const opt = document.createElement('option');
        opt.value = p.index;
        opt.textContent = p.name;
        sel.appendChild(opt);
    });
    sel.value = state.current_palette;
    sel.onchange = () => send({ type: 'palette', index: parseInt(sel.value) });
}

function buildParamControls() {
    const container = document.getElementById('param-list');
    const title = document.getElementById('params-title');
    container.innerHTML = '';
    title.textContent = state.current_mode ? `${state.current_mode} Parameters` : 'Parameters';

    const meta = state.meta;
    if (!meta || Object.keys(meta).length === 0) return;

    Object.entries(meta).forEach(([key, desc]) => {
        const row = document.createElement('div');
        row.className = 'param-row';

        // Input jack (patch target)
        const jack = document.createElement('div');
        jack.className = 'param-jack';
        jack.dataset.param = key;
        jack.title = `Patch target: ${key}`;
        jack.addEventListener('mouseup', (e) => finishPatch(key, e));
        jack.addEventListener('touchend', (e) => finishPatch(key, e));

        // Label
        const label = document.createElement('span');
        label.className = 'param-label';
        label.textContent = desc.label || key;
        label.title = `${key} [${desc.min} - ${desc.max}]`;

        // Slider
        const slider = document.createElement('input');
        slider.type = 'range';
        slider.className = 'param-slider';
        slider.min = desc.min;
        slider.max = desc.max;
        slider.step = desc.step;
        slider.value = state.params[key] !== undefined ? state.params[key] : desc.default;

        // Value display
        const valSpan = document.createElement('span');
        valSpan.className = 'param-value';
        valSpan.id = `param-val-${key}`;
        valSpan.textContent = formatValue(slider.value, desc.type);

        slider.oninput = () => {
            let val = desc.type === 'int' ? parseInt(slider.value) : parseFloat(slider.value);
            valSpan.textContent = formatValue(val, desc.type);
            send({ type: 'param', key: key, value: val });
            state.params[key] = val;
        };

        row.appendChild(jack);
        row.appendChild(label);
        row.appendChild(slider);
        row.appendChild(valSpan);
        container.appendChild(row);
    });
}

function formatValue(val, type) {
    if (type === 'int') return Math.round(val).toString();
    const n = parseFloat(val);
    if (Math.abs(n) >= 100) return n.toFixed(0);
    if (Math.abs(n) >= 10) return n.toFixed(1);
    return n.toFixed(2);
}

function buildOperatorCards() {
    // Called once on initial state; re-called if operator list changes
    const container = document.getElementById('operator-list');
    container.innerHTML = '';

    // Standard operator names
    const opNames = [
        'envelope', 'onset', 'centroid', 'flux',
        'sub_bass', 'bass', 'low_mid', 'mid', 'upper_mid', 'presence', 'brilliance',
        'lfo_1', 'lfo_2',
    ];

    // Also add any operators from state
    Object.keys(state.operators).forEach(name => {
        if (!opNames.includes(name)) opNames.push(name);
    });

    // Add trigger sources
    for (let i = 0; i < 8; i++) {
        opNames.push(`trigger_${i}`);
    }

    opNames.forEach(name => {
        const card = document.createElement('div');
        card.className = 'op-card';
        card.dataset.op = name;

        const nameSpan = document.createElement('span');
        nameSpan.className = 'op-name';
        nameSpan.textContent = name.replace(/_/g, ' ');

        const barOuter = document.createElement('div');
        barOuter.className = 'op-value-bar';
        const barFill = document.createElement('div');
        barFill.className = 'op-value-fill';
        barFill.id = `op-bar-${name}`;
        barFill.style.width = '0%';
        barOuter.appendChild(barFill);

        const jack = document.createElement('div');
        jack.className = 'op-jack';
        jack.dataset.op = name;
        jack.title = `Drag to connect: ${name}`;
        jack.addEventListener('mousedown', (e) => startPatch(name, e));
        jack.addEventListener('touchstart', (e) => startPatch(name, e));

        card.appendChild(nameSpan);
        card.appendChild(barOuter);
        card.appendChild(jack);
        container.appendChild(card);
    });
}

function buildTriggerPads() {
    const container = document.getElementById('trigger-pads');
    container.innerHTML = '';
    const keys = ['Q', 'W', 'E', 'R', 'A', 'S', 'D', 'F'];

    for (let i = 0; i < 8; i++) {
        const pad = document.createElement('div');
        pad.className = 'trigger-pad';
        pad.dataset.pad = i;

        const label = document.createElement('span');
        label.className = 'pad-label';
        label.textContent = `${keys[i]}`;

        pad.appendChild(label);

        pad.addEventListener('mousedown', () => {
            send({ type: 'trigger', pad: i });
            pad.classList.add('firing');
        });
        pad.addEventListener('mouseup', () => pad.classList.remove('firing'));
        pad.addEventListener('mouseleave', () => pad.classList.remove('firing'));
        pad.addEventListener('touchstart', (e) => {
            e.preventDefault();
            send({ type: 'trigger', pad: i });
            pad.classList.add('firing');
        });
        pad.addEventListener('touchend', () => pad.classList.remove('firing'));

        container.appendChild(pad);
    }
}

function buildBandMeters() {
    const container = document.getElementById('band-meters');
    const bandNames = ['SUB', 'BAS', 'LMD', 'MID', 'UMD', 'PRS', 'BRI'];
    container.innerHTML = '<span class="meter-label">BANDS</span>';

    bandNames.forEach((name, i) => {
        const meter = document.createElement('div');
        meter.className = 'band-meter';
        meter.title = name;
        const fill = document.createElement('div');
        fill.className = 'band-fill';
        fill.id = `band-${i}`;
        meter.appendChild(fill);
        container.appendChild(meter);
    });
}

// ---- Update UI ----

function updateReadouts() {
    const r = state.readouts;

    // Amplitude
    const ampBar = document.getElementById('meter-amp');
    if (ampBar) {
        const amp = (r.amplitude || 0) * 100;
        ampBar.style.width = `${Math.min(100, amp)}%`;
        ampBar.style.background = amp > 80 ? 'var(--red)' : amp > 50 ? 'var(--yellow)' : 'var(--green)';
    }

    // Beat
    const beatDot = document.getElementById('beat-indicator');
    if (beatDot) {
        if (r.beat) {
            beatDot.classList.add('active');
            setTimeout(() => beatDot.classList.remove('active'), 100);
        }
    }

    // FPS
    const fpsEl = document.getElementById('meter-fps');
    if (fpsEl) fpsEl.textContent = Math.round(r.fps || 0);

    // Bands
    const bands = r.bands || [];
    for (let i = 0; i < 7; i++) {
        const fill = document.getElementById(`band-${i}`);
        if (fill) {
            const h = Math.min(100, (bands[i] || 0) * 400);
            fill.style.height = `${h}%`;
        }
    }

    // Transport button states
    const recBtn = document.getElementById('btn-record');
    if (recBtn) {
        if (r.recording) {
            recBtn.classList.add('active');
            recBtn.textContent = 'REC';
        } else {
            recBtn.classList.remove('active');
            recBtn.textContent = 'REC';
        }
    }
    const expoBtn = document.getElementById('btn-exhibition');
    if (expoBtn) {
        if (r.exhibition) {
            expoBtn.classList.add('active');
        } else {
            expoBtn.classList.remove('active');
        }
    }
}

function updateOperators() {
    const ops = state.operators;
    const triggers = state.triggers;

    Object.entries(ops).forEach(([name, val]) => {
        const bar = document.getElementById(`op-bar-${name}`);
        if (bar) bar.style.width = `${Math.min(100, val * 100)}%`;
    });

    Object.entries(triggers).forEach(([name, val]) => {
        const bar = document.getElementById(`op-bar-${name}`);
        if (bar) bar.style.width = `${Math.min(100, val * 100)}%`;
    });
}

function updateTriggerPads() {
    const triggers = state.triggers;
    document.querySelectorAll('.trigger-pad').forEach(pad => {
        const idx = parseInt(pad.dataset.pad);
        const val = triggers[`trigger_${idx}`] || 0;
        if (val > 0.1) {
            pad.classList.add('firing');
        } else {
            pad.classList.remove('firing');
        }
    });
}

// ---- Patch Cables ----

function startPatch(sourceName, e) {
    e.preventDefault();
    const rect = e.target.getBoundingClientRect();
    patchDrag = {
        source: sourceName,
        startX: rect.left + rect.width / 2,
        startY: rect.top + rect.height / 2,
    };

    // Add temp cable
    const svg = document.getElementById('patch-bay');
    const tempLine = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    tempLine.id = 'temp-cable';
    tempLine.setAttribute('stroke', CABLE_COLORS[sourceName.length % CABLE_COLORS.length]);
    tempLine.setAttribute('stroke-width', '2');
    tempLine.setAttribute('fill', 'none');
    tempLine.setAttribute('stroke-dasharray', '4 4');
    svg.appendChild(tempLine);

    document.addEventListener('mousemove', dragPatch);
    document.addEventListener('mouseup', cancelPatch);
    document.addEventListener('touchmove', dragPatch);
    document.addEventListener('touchend', cancelPatch);
}

function dragPatch(e) {
    if (!patchDrag) return;
    const svg = document.getElementById('patch-bay');
    const tempLine = document.getElementById('temp-cable');
    if (!tempLine) return;

    const clientX = e.touches ? e.touches[0].clientX : e.clientX;
    const clientY = e.touches ? e.touches[0].clientY : e.clientY;
    const svgRect = svg.getBoundingClientRect();

    const x1 = patchDrag.startX - svgRect.left;
    const y1 = patchDrag.startY - svgRect.top;
    const x2 = clientX - svgRect.left;
    const y2 = clientY - svgRect.top;

    const cpOffset = Math.abs(x2 - x1) * 0.5 + 30;
    const d = `M ${x1} ${y1} C ${x1 + cpOffset} ${y1}, ${x2 - cpOffset} ${y2}, ${x2} ${y2}`;
    tempLine.setAttribute('d', d);
}

function finishPatch(targetParam, e) {
    if (!patchDrag) return;
    e.preventDefault();
    e.stopPropagation();

    send({
        type: 'patch',
        source: patchDrag.source,
        target: targetParam,
        amount: 1.0,
        offset: 0.0,
    });

    cleanupPatchDrag();
}

function cancelPatch(e) {
    // Only cancel if not dropping on a param jack
    if (e.target && e.target.classList && e.target.classList.contains('param-jack')) return;
    cleanupPatchDrag();
}

function cleanupPatchDrag() {
    patchDrag = null;
    const tempLine = document.getElementById('temp-cable');
    if (tempLine) tempLine.remove();
    document.removeEventListener('mousemove', dragPatch);
    document.removeEventListener('mouseup', cancelPatch);
    document.removeEventListener('touchmove', dragPatch);
    document.removeEventListener('touchend', cancelPatch);
}

function updatePatchCables() {
    const svg = document.getElementById('patch-bay');
    // Remove existing cables (but not temp)
    svg.querySelectorAll('.cable').forEach(c => c.remove());

    const svgRect = svg.getBoundingClientRect();

    state.patches.forEach((patch, i) => {
        const sourceJack = document.querySelector(`.op-jack[data-op="${patch.source}"]`);
        const targetJack = document.querySelector(`.param-jack[data-param="${patch.target}"]`);

        if (!sourceJack || !targetJack) return;

        const srcRect = sourceJack.getBoundingClientRect();
        const tgtRect = targetJack.getBoundingClientRect();

        const x1 = srcRect.left + srcRect.width / 2 - svgRect.left;
        const y1 = srcRect.top + srcRect.height / 2 - svgRect.top;
        const x2 = tgtRect.left + tgtRect.width / 2 - svgRect.left;
        const y2 = tgtRect.top + tgtRect.height / 2 - svgRect.top;

        const cpOffset = Math.abs(x2 - x1) * 0.4 + 30;
        const d = `M ${x1} ${y1} C ${x1 + cpOffset} ${y1}, ${x2 - cpOffset} ${y2}, ${x2} ${y2}`;

        const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
        path.classList.add('cable');
        path.setAttribute('d', d);
        path.setAttribute('stroke', CABLE_COLORS[i % CABLE_COLORS.length]);
        path.setAttribute('stroke-width', '2');
        path.setAttribute('fill', 'none');
        path.setAttribute('opacity', '0.8');
        path.style.pointerEvents = 'stroke';
        path.addEventListener('click', () => {
            send({ type: 'unpatch', source: patch.source, target: patch.target });
        });

        svg.appendChild(path);

        // Mark target jack as patched
        targetJack.classList.add('patched');
    });

    // Unmark unpatched jacks
    document.querySelectorAll('.param-jack').forEach(jack => {
        const param = jack.dataset.param;
        const isPatched = state.patches.some(p => p.target === param);
        if (!isPatched) jack.classList.remove('patched');
    });
}

// ---- Transport controls ----

function setupTransport() {
    // Sensitivity
    const sensSlider = document.getElementById('sensitivity');
    const sensVal = document.getElementById('sensitivity-val');
    sensSlider.oninput = () => {
        sensVal.textContent = parseFloat(sensSlider.value).toFixed(1);
        send({ type: 'sensitivity', value: parseFloat(sensSlider.value) });
    };

    // Glitch
    const glitchToggle = document.getElementById('glitch-toggle');
    const glitchSlider = document.getElementById('glitch-intensity');
    const glitchVal = document.getElementById('glitch-val');
    glitchToggle.onchange = () => {
        send({ type: 'glitch', enabled: glitchToggle.checked });
    };
    glitchSlider.oninput = () => {
        glitchVal.textContent = parseFloat(glitchSlider.value).toFixed(2);
        send({ type: 'glitch', intensity: parseFloat(glitchSlider.value) });
    };

    // Buttons
    document.getElementById('btn-record').onclick = () => {
        send({ type: 'action', action: 'toggle_record' });
    };
    document.getElementById('btn-exhibition').onclick = () => {
        send({ type: 'action', action: 'toggle_exhibition' });
    };
    document.getElementById('btn-fullscreen').onclick = () => {
        send({ type: 'action', action: 'toggle_fullscreen' });
    };
}

// ---- Keyboard triggers ----

function setupKeyboard() {
    const keyMap = { q: 0, w: 1, e: 2, r: 3, a: 4, s: 5, d: 6, f: 7 };
    document.addEventListener('keydown', (e) => {
        // Don't trigger if typing in an input
        if (e.target.tagName === 'INPUT' || e.target.tagName === 'SELECT') return;
        const pad = keyMap[e.key.toLowerCase()];
        if (pad !== undefined) {
            send({ type: 'trigger', pad: pad });
        }
    });
}

// ---- Init ----

window.addEventListener('DOMContentLoaded', () => {
    buildOperatorCards();
    buildTriggerPads();
    buildBandMeters();
    setupTransport();
    setupKeyboard();
    connect();
});
