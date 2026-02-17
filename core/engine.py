"""
Chaos Visualizer -- Render Engine
pygame initialization, main loop, mode dispatch, resolution upscale,
screen recording, exhibition mode.
"""

import os
import subprocess
import time
import pygame
from core.audio import AudioAnalyzer
from core.palettes import ALL_PALETTES
from glitch.overlay import apply_scanlines, apply_chromatic_aberration, apply_vignette, apply_flicker
from glitch.destroy import apply_row_shift, apply_block_corrupt, apply_color_bleed


class Engine:
    """Main render engine: event loop, mode dispatch, upscale."""

    TARGET_FPS = 43  # Odd number avoids sync artifacts
    RECORD_W = 1920  # Recording output width
    RECORD_H = 1080  # Recording output height
    EXHIBITION_INTERVAL = 12.0  # Seconds between preset changes in exhibition mode

    def __init__(self, modes, presets, fullscreen=False, device=None,
                 start_preset=0, sensitivity=1.0, file_player=None,
                 record_path=None, midi_controller=None,
                 shared_state=None, patch_matrix=None, trigger_bank=None,
                 global_ops=None):
        self.modes = modes
        self.presets = presets
        self.fullscreen = fullscreen

        # State
        self.current_mode_name = "spectrum"
        self.current_mode = None
        self.palette_idx = 0
        self.palette = ALL_PALETTES[0]
        self.render_w = 320
        self.render_h = 240
        self.glitch_enabled = False
        self.glitch_intensity = 0.5
        self.debug = False
        self.running = True
        self._frame_count = 0

        # Recording
        self.record_path = record_path
        self._recorder = None

        # Exhibition mode (auto-cycle presets)
        self.exhibition = False
        self._exhibition_timer = 0.0
        self._exhibition_preset_idx = 0

        # MIDI controller (optional)
        self.midi = midi_controller

        # Web control panel integration (optional)
        self.shared_state = shared_state
        self.patch_matrix = patch_matrix
        self.trigger_bank = trigger_bank
        self.global_ops = global_ops

        # Audio
        self.audio = AudioAnalyzer(device=device, sensitivity=sensitivity)
        self.file_player = file_player  # Optional file playback

        # Apply starting preset
        if 0 <= start_preset < len(presets):
            self._apply_preset(presets[start_preset])
            self._exhibition_preset_idx = start_preset

        # Set initial mode
        if self.current_mode_name in self.modes:
            self.current_mode = self.modes[self.current_mode_name]["instance"]

    def _apply_preset(self, preset):
        """Apply a preset configuration."""
        self.current_mode_name = preset["mode"]
        self.palette_idx = preset.get("palette_idx", 0)
        self.palette = ALL_PALETTES[self.palette_idx % len(ALL_PALETTES)]
        self.render_w = preset.get("width", 320)
        self.render_h = preset.get("height", 240)
        self.glitch_enabled = preset.get("glitch", False)
        self.glitch_intensity = preset.get("glitch_intensity", 0.5)
        if self.current_mode_name in self.modes:
            self.current_mode = self.modes[self.current_mode_name]["instance"]
        self._sync_mode_meta()

    def _start_recording(self):
        """Start ffmpeg subprocess for screen recording."""
        cmd = [
            "ffmpeg", "-y",
            "-f", "rawvideo",
            "-vcodec", "rawvideo",
            "-pix_fmt", "rgb24",
            "-s", f"{self.RECORD_W}x{self.RECORD_H}",
            "-r", str(self.TARGET_FPS),
            "-i", "-",
            "-c:v", "libx264",
            "-preset", "fast",
            "-crf", "18",
            "-pix_fmt", "yuv420p",
            self.record_path,
        ]
        self._recorder = subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL,
        )

    def _record_frame(self, render_surface):
        """Write one frame to the recording pipe."""
        if not self._recorder or not self._recorder.stdin:
            return
        # Upscale render surface to recording resolution
        rec_surface = pygame.transform.scale(render_surface,
                                             (self.RECORD_W, self.RECORD_H))
        raw = pygame.image.tostring(rec_surface, "RGB")
        try:
            self._recorder.stdin.write(raw)
        except BrokenPipeError:
            self._recorder = None

    def _stop_recording(self):
        """Close the recording pipe."""
        if self._recorder and self._recorder.stdin:
            self._recorder.stdin.close()
            self._recorder.wait()
            self._recorder = None

    def run(self):
        """Main loop."""
        pygame.init()

        # Get display info for fullscreen
        info = pygame.display.Info()
        if self.fullscreen:
            screen = pygame.display.set_mode(
                (info.current_w, info.current_h),
                pygame.FULLSCREEN,
            )
        else:
            screen = pygame.display.set_mode((960, 720))

        pygame.display.set_caption("CHAOS VISUALIZER")
        clock = pygame.time.Clock()

        # Render surface (low res)
        render_surface = pygame.Surface((self.render_w, self.render_h))

        # Start recording if requested
        if self.record_path:
            self._start_recording()

        # Start MIDI controller
        if self.midi:
            self.midi.start()

        # Start audio source
        if self.file_player:
            self.file_player.start()
        else:
            self.audio.start()

        mode_names = list(self.modes.keys())
        self._exhibition_timer = time.time()

        try:
            while self.running:
                # Events
                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        self.running = False
                    elif event.type == pygame.KEYDOWN:
                        self._handle_key(event.key, mode_names)

                # MIDI input
                if self.midi:
                    self._handle_midi(mode_names)

                # Exhibition mode: auto-cycle presets
                if self.exhibition and self.presets:
                    now = time.time()
                    # Cycle on timer OR on strong beat
                    beat_trigger = (hasattr(self.audio, 'beat') and self.audio.beat
                                    and now - self._exhibition_timer > self.EXHIBITION_INTERVAL * 0.7)
                    if now - self._exhibition_timer > self.EXHIBITION_INTERVAL or beat_trigger:
                        self._exhibition_preset_idx = (
                            (self._exhibition_preset_idx + 1) % len(self.presets)
                        )
                        self._apply_preset(self.presets[self._exhibition_preset_idx])
                        self._exhibition_timer = now

                # Recreate render surface if resolution changed
                if render_surface.get_size() != (self.render_w, self.render_h):
                    render_surface = pygame.Surface((self.render_w, self.render_h))

                # Update audio analysis
                self.audio.update()

                # Web control panel sync
                self._process_web_params(mode_names)

                # Update global operators + triggers + patch matrix
                if self.global_ops:
                    self.global_ops.update(self.audio)
                if self.trigger_bank:
                    self.trigger_bank.update()
                if self.patch_matrix and self.current_mode and self.global_ops:
                    self._apply_patch_matrix()

                # Push readouts to web UI
                self._push_readouts(clock)

                # Render current mode
                if self.current_mode:
                    self.current_mode.render(render_surface, self.audio, self.palette)
                else:
                    render_surface.fill(self.palette.background)

                # Glitch layer (post-process on render surface)
                if self.glitch_enabled:
                    gi = self.glitch_intensity
                    beat = self.audio.beat
                    seed = self._frame_count

                    # Overlay effects (always when glitch is on)
                    apply_scanlines(render_surface, gi * 0.8)
                    if gi > 0.3:
                        offset = max(1, int(gi * 3))
                        apply_chromatic_aberration(render_surface, offset)
                    apply_vignette(render_surface, gi * 0.4)
                    apply_flicker(render_surface, gi * 0.1, self._frame_count)

                    # Destroy effects (beat-reactive)
                    if beat or gi > 0.6:
                        apply_row_shift(render_surface, gi, beat, seed)
                    if beat or gi > 0.7:
                        apply_block_corrupt(render_surface, gi, beat, seed)
                    if gi > 0.5:
                        apply_color_bleed(render_surface, gi, beat)

                # Record frame (from render surface, before screen upscale)
                if self._recorder:
                    self._record_frame(render_surface)

                self._frame_count += 1

                # Upscale to screen (nearest-neighbor for chunky pixels)
                screen_w, screen_h = screen.get_size()
                scaled = pygame.transform.scale(render_surface, (screen_w, screen_h))
                screen.blit(scaled, (0, 0))

                # File progress bar (bottom of screen)
                if self.file_player and self.file_player.playing:
                    self._draw_progress_bar(screen)

                # Auto-quit when file finishes (non-loop mode)
                if self.file_player and self.file_player.finished and not self.file_player.loop:
                    self.running = False

                # Debug overlay
                if self.debug:
                    self._draw_debug(screen, clock)

                # Recording indicator
                if self._recorder:
                    self._draw_record_indicator(screen)

                pygame.display.flip()
                clock.tick(self.TARGET_FPS)

        finally:
            self._stop_recording()
            if self.midi:
                self.midi.stop()
            if self.file_player:
                self.file_player.stop()
            self.audio.stop()
            pygame.quit()

    def _draw_debug(self, screen, clock):
        """Render debug overlay on screen (font-free for Python 3.14 compat)."""
        fps = clock.get_fps()
        texts = [
            f"FPS:{fps:.0f}",
            f"M:{self.current_mode_name}",
            f"P:{self.palette.name}",
            f"{self.render_w}x{self.render_h}",
            f"A:{self.audio.amplitude_smooth:.2f}",
            f"B:{'*' if self.audio.beat else '-'}",
            f"S:{self.audio.sensitivity:.1f}x",
            f"G:{'ON' if self.glitch_enabled else 'off'} {self.glitch_intensity:.1f}",
            f"MIDI:{'ON' if self.midi and self.midi._available else 'off'}",
        ]
        # Try pygame.font first; fall back to pixel bars
        try:
            font = pygame.font.SysFont("monospace", 14)
            for i, text in enumerate(texts):
                surf = font.render(text, True, (255, 255, 255))
                screen.blit(surf, (4, 4 + i * 16))
        except Exception:
            # Fallback: draw amplitude bar and beat indicator as pixel rects
            sw, sh = screen.get_size()
            # Background bar
            pygame.draw.rect(screen, (0, 0, 0), (0, 0, 120, 60))
            # Amplitude bar (green)
            bar_w = int(self.audio.amplitude_smooth * 100)
            pygame.draw.rect(screen, (0, 200, 0), (4, 4, bar_w, 8))
            # Beat indicator (white flash)
            if self.audio.beat:
                pygame.draw.rect(screen, (255, 255, 255), (4, 16, 20, 8))
            # FPS indicator: bar length = fps (green if >30, red if <30)
            fps_color = (0, 200, 0) if fps > 30 else (200, 0, 0)
            pygame.draw.rect(screen, fps_color, (4, 28, int(fps), 8))
            # Sensitivity bar (blue)
            sens_w = int(self.audio.sensitivity * 20)
            pygame.draw.rect(screen, (50, 100, 255), (4, 40, sens_w, 8))

    def _draw_record_indicator(self, screen):
        """Draw red recording dot in top-right corner."""
        sw, sh = screen.get_size()
        # Blinking red dot
        if self._frame_count % 30 < 20:
            pygame.draw.circle(screen, (255, 0, 0), (sw - 16, 16), 8)
            pygame.draw.circle(screen, (200, 0, 0), (sw - 16, 16), 8, 1)

    def _draw_progress_bar(self, screen):
        """Draw file playback progress bar at bottom of screen."""
        sw, sh = screen.get_size()
        bar_h = 4
        bar_y = sh - bar_h
        progress = self.file_player.progress
        # Background (dark)
        pygame.draw.rect(screen, (30, 30, 30), (0, bar_y, sw, bar_h))
        # Progress (palette accent color)
        fill_w = int(sw * progress)
        if fill_w > 0:
            pygame.draw.rect(screen, self.palette.accent, (0, bar_y, fill_w, bar_h))

    def _handle_key(self, key, mode_names):
        """Handle keyboard input."""
        # ESC = quit
        if key == pygame.K_ESCAPE:
            self.running = False

        # 1-9 = presets 1-9, 0 = preset 10
        elif key in (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4, pygame.K_5,
                     pygame.K_6, pygame.K_7, pygame.K_8, pygame.K_9, pygame.K_0):
            if key == pygame.K_0:
                idx = 9  # Key 0 = preset 10
            else:
                idx = key - pygame.K_1
            if idx < len(self.presets):
                self._apply_preset(self.presets[idx])

        # TAB = cycle modes
        elif key == pygame.K_TAB:
            if mode_names:
                idx = mode_names.index(self.current_mode_name) if self.current_mode_name in mode_names else -1
                idx = (idx + 1) % len(mode_names)
                self.current_mode_name = mode_names[idx]
                self.current_mode = self.modes[self.current_mode_name]["instance"]

        # P = cycle palettes
        elif key == pygame.K_p:
            self.palette_idx = (self.palette_idx + 1) % len(ALL_PALETTES)
            self.palette = ALL_PALETTES[self.palette_idx]

        # G = toggle glitch
        elif key == pygame.K_g:
            self.glitch_enabled = not self.glitch_enabled

        # F = toggle fullscreen
        elif key == pygame.K_f:
            self.fullscreen = not self.fullscreen
            if self.fullscreen:
                info = pygame.display.Info()
                pygame.display.set_mode(
                    (info.current_w, info.current_h),
                    pygame.FULLSCREEN,
                )
            else:
                pygame.display.set_mode((960, 720))

        # UP/DOWN = glitch intensity
        elif key == pygame.K_UP:
            self.glitch_intensity = min(1.0, self.glitch_intensity + 0.1)
        elif key == pygame.K_DOWN:
            self.glitch_intensity = max(0.0, self.glitch_intensity - 0.1)

        # LEFT/RIGHT = sensitivity
        elif key == pygame.K_LEFT:
            self.audio.sensitivity = max(0.1, self.audio.sensitivity - 0.2)
        elif key == pygame.K_RIGHT:
            self.audio.sensitivity = min(5.0, self.audio.sensitivity + 0.2)

        # D = debug
        elif key == pygame.K_d:
            self.debug = not self.debug

        # E = exhibition mode (auto-cycle presets)
        elif key == pygame.K_e:
            self.exhibition = not self.exhibition
            self._exhibition_timer = time.time()

        # R = toggle recording
        elif key == pygame.K_r:
            if self._recorder:
                self._stop_recording()
            else:
                if not self.record_path:
                    self.record_path = os.path.join(
                        os.path.expanduser("~"), "chaos_recording.mp4"
                    )
                self._start_recording()

        # SPACE = panic reset
        elif key == pygame.K_SPACE:
            if self.presets:
                self._apply_preset(self.presets[0])
            self.glitch_enabled = False
            self.exhibition = False

    def _sync_mode_meta(self):
        """Push current mode's ParamDescriptor metadata to SharedState."""
        if not self.shared_state or not self.current_mode:
            return
        if hasattr(self.current_mode, 'PARAMS'):
            meta = {k: v.to_dict() for k, v in self.current_mode.PARAMS.items()}
            self.shared_state.set_mode_params_meta(meta)
            # Also push current param values
            if hasattr(self.current_mode, 'params'):
                self.shared_state.set_params_bulk(self.current_mode.params.copy())

    def _process_web_params(self, mode_names):
        """Read dirty params from SharedState and apply to engine/mode."""
        if not self.shared_state:
            return
        dirty = self.shared_state.get_dirty_params()
        if not dirty:
            return

        for key, value in dirty.items():
            # Engine-level special params (prefixed with _)
            if key == "_load_preset":
                idx = int(value)
                if 0 <= idx < len(self.presets):
                    self._apply_preset(self.presets[idx])
            elif key == "_switch_mode":
                if value in self.modes:
                    self.current_mode_name = value
                    self.current_mode = self.modes[value]["instance"]
                    self._sync_mode_meta()
            elif key == "_switch_palette":
                idx = int(value) % len(ALL_PALETTES)
                self.palette_idx = idx
                self.palette = ALL_PALETTES[idx]
            elif key == "_glitch_enabled":
                self.glitch_enabled = bool(value)
            elif key == "_glitch_intensity":
                self.glitch_intensity = max(0.0, min(1.0, float(value)))
            elif key == "_sensitivity":
                self.audio.sensitivity = max(0.1, min(5.0, float(value)))
            elif key == "_action":
                self._handle_web_action(str(value))
            elif not key.startswith("_"):
                # Mode-level param
                if self.current_mode and hasattr(self.current_mode, 'params'):
                    if key in self.current_mode.params:
                        # Clamp via descriptor if available
                        if hasattr(self.current_mode, 'PARAMS') and key in self.current_mode.PARAMS:
                            value = self.current_mode.PARAMS[key].clamp(value)
                        self.current_mode.params[key] = value

    def _handle_web_action(self, action):
        """Handle UI button actions."""
        if action == "toggle_record":
            if self._recorder:
                self._stop_recording()
            else:
                if not self.record_path:
                    self.record_path = os.path.join(
                        os.path.expanduser("~"), "chaos_recording.mp4"
                    )
                self._start_recording()
        elif action == "toggle_exhibition":
            self.exhibition = not self.exhibition
            self._exhibition_timer = time.time()
        elif action == "toggle_fullscreen":
            self.fullscreen = not self.fullscreen
            if self.fullscreen:
                info = pygame.display.Info()
                pygame.display.set_mode(
                    (info.current_w, info.current_h),
                    pygame.FULLSCREEN,
                )
            else:
                pygame.display.set_mode((960, 720))

    def _apply_patch_matrix(self):
        """Apply patch matrix: route operator values to mode params."""
        if not self.current_mode or not hasattr(self.current_mode, 'params'):
            return
        if not hasattr(self.current_mode, 'PARAMS'):
            return

        # Collect operator values
        op_values = {}
        if self.global_ops:
            for name in self.global_ops._operators:
                op_values[name] = getattr(self.global_ops, name, 0.0)

        # Add trigger values
        if self.trigger_bank:
            op_values.update(self.trigger_bank.get_values())

        self.patch_matrix.apply(op_values, self.current_mode.params,
                                self.current_mode.PARAMS)

    def _push_readouts(self, clock):
        """Push engine state to SharedState for web UI readouts."""
        if not self.shared_state:
            return

        readouts = {
            "amplitude": self.audio.amplitude_smooth,
            "beat": bool(self.audio.beat),
            "fps": clock.get_fps(),
            "mode": self.current_mode_name,
            "palette": self.palette.name if self.palette else "",
            "palette_idx": self.palette_idx,
            "glitch_enabled": self.glitch_enabled,
            "glitch_intensity": self.glitch_intensity,
            "sensitivity": self.audio.sensitivity,
            "recording": self._recorder is not None,
            "exhibition": self.exhibition,
        }

        # Band energies
        if hasattr(self.audio, 'bands') and self.audio.bands is not None:
            readouts["bands"] = self.audio.bands.tolist()

        # Operator values (prefixed with op_ for UI to identify)
        if self.global_ops:
            for name in self.global_ops._operators:
                readouts[f"op_{name}"] = getattr(self.global_ops, name, 0.0)

        # Trigger values
        if self.trigger_bank:
            readouts.update(self.trigger_bank.get_values())

        self.shared_state.set_readouts_bulk(readouts)

    def _handle_midi(self, mode_names):
        """Process MIDI controller input."""
        actions = self.midi.poll()
        for action in actions:
            if action["type"] == "cc":
                param = action["param"]
                value = action["value"]

                if param == "sensitivity":
                    self.audio.sensitivity = value
                elif param == "glitch_intensity":
                    self.glitch_intensity = value
                elif param == "glitch_toggle":
                    self.glitch_enabled = value > 0.5
                elif param == "palette_select":
                    idx = int(value) % len(ALL_PALETTES)
                    self.palette_idx = idx
                    self.palette = ALL_PALETTES[idx]
                elif param == "exhibition_toggle":
                    new_state = value > 0.5
                    if new_state != self.exhibition:
                        self.exhibition = new_state
                        self._exhibition_timer = time.time()

            elif action["type"] == "note":
                act = action["action"]
                val = action["value"]

                if act == "preset" and val is not None:
                    if 0 <= val < len(self.presets):
                        self._apply_preset(self.presets[val])
                elif act == "mode" and val is not None:
                    if 0 <= val < len(mode_names):
                        self.current_mode_name = mode_names[val]
                        self.current_mode = self.modes[self.current_mode_name]["instance"]
                elif act == "glitch_toggle":
                    self.glitch_enabled = not self.glitch_enabled
                elif act == "recording_toggle":
                    if self._recorder:
                        self._stop_recording()
                    else:
                        if not self.record_path:
                            self.record_path = os.path.join(
                                os.path.expanduser("~"), "chaos_recording.mp4"
                            )
                        self._start_recording()
                elif act == "exhibition_toggle":
                    self.exhibition = not self.exhibition
                    self._exhibition_timer = time.time()
                elif act == "debug_toggle":
                    self.debug = not self.debug
                elif act == "panic":
                    if self.presets:
                        self._apply_preset(self.presets[0])
                    self.glitch_enabled = False
                    self.exhibition = False
