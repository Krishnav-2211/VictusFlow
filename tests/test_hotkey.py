"""Tests for global push-to-talk hotkey parsing and key-repeat suppression."""

from pynput import keyboard

from core.hotkey import GlobalShortcutSet, PushToTalkHotkey, parse_hotkey


def test_parse_hotkey() -> None:
    assert parse_hotkey("ctrl+shift+space") == frozenset({"ctrl", "shift", "space"})
    assert parse_hotkey("Control + LShift + Space") == frozenset({"ctrl", "shift", "space"})


def test_push_to_talk_ignores_key_repeat_and_triggers_once() -> None:
    activations = 0
    deactivations = 0

    def on_act() -> None:
        nonlocal activations
        activations += 1

    def on_deact() -> None:
        nonlocal deactivations
        deactivations += 1

    hotkey = PushToTalkHotkey("ctrl+shift+space", on_act, on_deact)
    # Run synchronously in test by replacing _dispatch
    hotkey._dispatch = lambda cb: cb()  # type: ignore[method-assign]

    hotkey._handle_press(keyboard.Key.ctrl_l)
    hotkey._handle_press(keyboard.Key.shift_l)
    hotkey._handle_press(keyboard.Key.space)
    # Simulated Windows key-repeat while held
    hotkey._handle_press(keyboard.Key.space)
    hotkey._handle_press(keyboard.Key.space)

    assert activations == 1
    assert deactivations == 0
    assert hotkey.is_active is True

    hotkey._handle_release(keyboard.Key.space)
    hotkey._handle_release(keyboard.Key.shift_l)
    hotkey._handle_release(keyboard.Key.ctrl_l)

    assert deactivations == 1
    assert hotkey.is_active is False


def test_double_tap_hands_free_lock_and_unlock() -> None:
    events: list[str] = []
    hotkey = PushToTalkHotkey(
        "ctrl+shift+space",
        on_activate=lambda: events.append("activate"),
        on_deactivate=lambda: events.append("deactivate"),
        on_lock=lambda: events.append("lock"),
        double_tap_lock=True,
        double_tap_window_seconds=0.5,
    )
    hotkey._dispatch = lambda cb: cb()  # type: ignore[method-assign]

    # Tap 1 (quick press & release)
    hotkey._handle_press(keyboard.Key.ctrl_l)
    hotkey._handle_press(keyboard.Key.shift_l)
    hotkey._handle_press(keyboard.Key.space)
    hotkey._handle_release(keyboard.Key.space)
    hotkey._handle_release(keyboard.Key.shift_l)
    hotkey._handle_release(keyboard.Key.ctrl_l)

    # Tap 2 -> locks hands-free; releasing keys must keep it active
    hotkey._handle_press(keyboard.Key.ctrl_l)
    hotkey._handle_press(keyboard.Key.shift_l)
    hotkey._handle_press(keyboard.Key.space)
    hotkey._handle_release(keyboard.Key.space)
    hotkey._handle_release(keyboard.Key.shift_l)
    hotkey._handle_release(keyboard.Key.ctrl_l)

    assert hotkey.is_locked is True
    assert hotkey.is_active is True
    assert events == ["activate", "deactivate", "lock"]

    # Press 3 -> unlocks and stops
    hotkey._handle_press(keyboard.Key.ctrl_l)
    hotkey._handle_press(keyboard.Key.shift_l)
    hotkey._handle_press(keyboard.Key.space)
    hotkey._handle_release(keyboard.Key.space)
    hotkey._handle_release(keyboard.Key.shift_l)
    hotkey._handle_release(keyboard.Key.ctrl_l)

    assert hotkey.is_locked is False
    assert hotkey.is_active is False
    assert events == ["activate", "deactivate", "lock", "deactivate"]


def test_global_shortcut_set_win_alt_123() -> None:
    fired: list[str] = []
    gs = GlobalShortcutSet(
        {
            "win+alt+1": lambda: fired.append("prompt"),
            "win+alt+2": lambda: fired.append("polish"),
            "win+alt+3": lambda: fired.append("email"),
        }
    )
    gs._dispatch = lambda cb: cb()  # type: ignore[method-assign]

    gs._handle_press(keyboard.Key.cmd_l)
    gs._handle_press(keyboard.Key.alt_l)
    gs._handle_press(keyboard.KeyCode.from_vk(0x31))  # 1
    gs._handle_press(keyboard.KeyCode.from_vk(0x31))  # repeat ignored
    gs._handle_release(keyboard.KeyCode.from_vk(0x31))
    gs._handle_press(keyboard.KeyCode.from_vk(0x32))  # 2
    gs._handle_release(keyboard.KeyCode.from_vk(0x32))
    gs._handle_press(keyboard.KeyCode.from_vk(0x33))  # 3
    gs._handle_release(keyboard.KeyCode.from_vk(0x33))
    gs._handle_release(keyboard.Key.alt_l)
    gs._handle_release(keyboard.Key.cmd_l)

    assert fired == ["prompt", "polish", "email"]
