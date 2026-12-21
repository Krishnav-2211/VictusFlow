"""Global push-to-talk hotkey listener for VictusFlow."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable

from pynput import keyboard

logger = logging.getLogger(__name__)

# Canonical key names mapped to Windows virtual key codes where helpful
_MODIFIER_ALIASES = {
    "ctrl": "ctrl",
    "control": "ctrl",
    "lctrl": "ctrl",
    "rctrl": "ctrl",
    "shift": "shift",
    "lshift": "shift",
    "rshift": "shift",
    "alt": "alt",
    "lalt": "alt",
    "ralt": "alt",
    "win": "cmd",
    "cmd": "cmd",
    "super": "cmd",
}

_SPECIAL_KEY_ALIASES = {
    "space": "space",
    "enter": "enter",
    "return": "enter",
    "tab": "tab",
    "esc": "esc",
    "escape": "esc",
    "backspace": "backspace",
}

_VK_TO_CANONICAL = {
    0x10: "shift",
    0xA0: "shift",
    0xA1: "shift",
    0x11: "ctrl",
    0xA2: "ctrl",
    0xA3: "ctrl",
    0x12: "alt",
    0xA4: "alt",
    0xA5: "alt",
    0x5B: "cmd",
    0x5C: "cmd",
    0x20: "space",
    0x0D: "enter",
    0x09: "tab",
    0x1B: "esc",
    0x08: "backspace",
}


def parse_hotkey(hotkey_str: str) -> frozenset[str]:
    """Parse a hotkey string like 'ctrl+shift+space' into canonical key names."""
    parts = [p.strip().lower() for p in hotkey_str.split("+") if p.strip()]
    if not parts:
        raise ValueError("Hotkey string cannot be empty.")

    canonical: set[str] = set()
    for part in parts:
        if part in _MODIFIER_ALIASES:
            canonical.add(_MODIFIER_ALIASES[part])
        elif part in _SPECIAL_KEY_ALIASES:
            canonical.add(_SPECIAL_KEY_ALIASES[part])
        elif len(part) == 1:
            canonical.add(part)
        elif part.startswith("f") and part[1:].isdigit():
            canonical.add(part)
        else:
            raise ValueError(f"Unsupported key in hotkey '{hotkey_str}': {part}")
    return frozenset(canonical)


def _canonicalize_pynput_key(key: keyboard.Key | keyboard.KeyCode | None) -> str | None:
    """Convert a pynput key event into a canonical key name."""
    if key is None:
        return None

    if isinstance(key, keyboard.Key):
        if key in (keyboard.Key.ctrl, keyboard.Key.ctrl_l, keyboard.Key.ctrl_r):
            return "ctrl"
        if key in (keyboard.Key.shift, keyboard.Key.shift_l, keyboard.Key.shift_r):
            return "shift"
        if key in (keyboard.Key.alt, keyboard.Key.alt_l, keyboard.Key.alt_r, keyboard.Key.alt_gr):
            return "alt"
        if key in (keyboard.Key.cmd, keyboard.Key.cmd_l, keyboard.Key.cmd_r):
            return "cmd"
        if key == keyboard.Key.space:
            return "space"
        if key == keyboard.Key.enter:
            return "enter"
        if key == keyboard.Key.tab:
            return "tab"
        if key == keyboard.Key.esc:
            return "esc"
        if key == keyboard.Key.backspace:
            return "backspace"
        name = getattr(key, "name", None)
        if isinstance(name, str) and name.startswith("f") and name[1:].isdigit():
            return name.lower()
        return None

    if isinstance(key, keyboard.KeyCode):
        vk = getattr(key, "vk", None)
        if vk in _VK_TO_CANONICAL:
            return _VK_TO_CANONICAL[vk]
        if vk is not None and 0x41 <= vk <= 0x5A:
            return chr(vk).lower()
        if vk is not None and 0x30 <= vk <= 0x39:
            return chr(vk)
        if vk is not None and 0x70 <= vk <= 0x87:
            return f"f{vk - 0x6F}"
        char = getattr(key, "char", None)
        if isinstance(char, str) and len(char) == 1:
            return char.lower()

    return None


class PushToTalkHotkey:
    """Global push-to-talk hotkey monitor with optional double-tap hands-free lock."""

    def __init__(
        self,
        hotkey_str: str,
        on_activate: Callable[[], None],
        on_deactivate: Callable[[], None],
        on_lock: Callable[[], None] | None = None,
        double_tap_lock: bool = True,
        double_tap_window_seconds: float = 0.40,
    ) -> None:
        self.hotkey_str = hotkey_str
        self.required_keys = parse_hotkey(hotkey_str)
        self._on_activate = on_activate
        self._on_deactivate = on_deactivate
        self._on_lock = on_lock
        self.double_tap_lock = double_tap_lock
        self.double_tap_window_seconds = double_tap_window_seconds

        self._lock = threading.Lock()
        self._pressed_keys: set[str] = set()
        self._active = False
        self._locked = False
        self._combo_held = False
        self._press_time: float = 0.0
        self._last_tap_release_time: float = 0.0
        self._listener: keyboard.Listener | None = None

    @property
    def is_active(self) -> bool:
        with self._lock:
            return self._active

    @property
    def is_locked(self) -> bool:
        with self._lock:
            return self._locked

    def _dispatch(self, callback: Callable[[], None]) -> None:
        """Run callback off the keyboard hook thread so Windows hook never stalls."""
        thread = threading.Thread(target=callback, daemon=True)
        thread.start()

    def _handle_press(self, key: keyboard.Key | keyboard.KeyCode | None) -> None:
        name = _canonicalize_pynput_key(key)
        if not name:
            return

        action: Callable[[], None] | None = None
        with self._lock:
            self._pressed_keys.add(name)
            if not self._combo_held and self.required_keys.issubset(self._pressed_keys):
                self._combo_held = True
                now = time.monotonic()

                if self._locked:
                    # Single press while hands-free locked -> stop & transcribe
                    self._locked = False
                    self._active = False
                    self._last_tap_release_time = 0.0
                    action = self._on_deactivate
                elif not self._active:
                    if (
                        self.double_tap_lock
                        and (now - self._last_tap_release_time) <= self.double_tap_window_seconds
                    ):
                        self._active = True
                        self._locked = True
                        self._last_tap_release_time = 0.0
                        action = self._on_lock or self._on_activate
                    else:
                        self._active = True
                        self._press_time = now
                        action = self._on_activate

        if action is not None:
            self._dispatch(action)

    def _handle_release(self, key: keyboard.Key | keyboard.KeyCode | None) -> None:
        name = _canonicalize_pynput_key(key)
        if not name:
            return

        should_deactivate = False
        with self._lock:
            self._pressed_keys.discard(name)
            if self._combo_held and not self.required_keys.issubset(self._pressed_keys):
                self._combo_held = False
                if self._locked:
                    # Stay active in hands-free mode when keys are released
                    return
                if self._active:
                    self._active = False
                    now = time.monotonic()
                    if (now - self._press_time) <= self.double_tap_window_seconds:
                        self._last_tap_release_time = now
                    should_deactivate = True

        if should_deactivate:
            self._dispatch(self._on_deactivate)

    def start(self) -> None:
        """Start listening for global key events."""
        with self._lock:
            if self._listener is not None:
                return
            self._pressed_keys.clear()
            self._active = False
            self._locked = False
            self._combo_held = False
            self._listener = keyboard.Listener(
                on_press=self._handle_press,
                on_release=self._handle_release,
            )
            self._listener.start()

    def stop(self) -> None:
        """Stop listening and reset key state."""
        with self._lock:
            listener = self._listener
            self._listener = None
            was_active = self._active
            self._active = False
            self._locked = False
            self._combo_held = False
            self._pressed_keys.clear()

        if listener is not None:
            listener.stop()
            listener.join(timeout=2.0)

        if was_active:
            self._dispatch(self._on_deactivate)


class GlobalShortcutSet:
    """Monitors one-shot global shortcut bindings (e.g. Ctrl+Alt+1/2/3)."""

    def __init__(self, bindings: dict[str, Callable[[], None]]) -> None:
        self._bindings: list[tuple[frozenset[str], Callable[[], None]]] = [
            (parse_hotkey(combo), cb) for combo, cb in bindings.items()
        ]
        self._lock = threading.Lock()
        self._pressed_keys: set[str] = set()
        self._triggered: set[frozenset[str]] = set()
        self._listener: keyboard.Listener | None = None

    def _dispatch(self, callback: Callable[[], None]) -> None:
        threading.Thread(target=callback, daemon=True).start()

    def _handle_press(self, key: keyboard.Key | keyboard.KeyCode | None) -> None:
        name = _canonicalize_pynput_key(key)
        if not name:
            return
        to_fire: list[Callable[[], None]] = []
        with self._lock:
            self._pressed_keys.add(name)
            for req, cb in self._bindings:
                if req not in self._triggered and req.issubset(self._pressed_keys):
                    self._triggered.add(req)
                    to_fire.append(cb)
        for cb in to_fire:
            self._dispatch(cb)

    def _handle_release(self, key: keyboard.Key | keyboard.KeyCode | None) -> None:
        name = _canonicalize_pynput_key(key)
        if not name:
            return
        with self._lock:
            self._pressed_keys.discard(name)
            for req, _ in self._bindings:
                if req in self._triggered and not req.issubset(self._pressed_keys):
                    self._triggered.discard(req)

    def start(self) -> None:
        with self._lock:
            if self._listener is not None:
                return
            self._pressed_keys.clear()
            self._triggered.clear()
            self._listener = keyboard.Listener(
                on_press=self._handle_press,
                on_release=self._handle_release,
            )
            self._listener.start()

    def stop(self) -> None:
        with self._lock:
            listener = self._listener
            self._listener = None
            self._pressed_keys.clear()
            self._triggered.clear()
        if listener is not None:
            listener.stop()
            listener.join(timeout=2.0)
