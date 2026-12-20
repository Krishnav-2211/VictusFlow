"""Tests for TextInjector, clipboard restoration, and error recovery."""

import ctypes
from pathlib import Path
from unittest.mock import patch

import pytest

from core.injector import (
    INPUT,
    InjectionError,
    TextInjector,
    _get_clipboard_text_backup,
    _set_clipboard_text,
)


def test_win32_input_struct_size() -> None:
    expected = 40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28
    assert ctypes.sizeof(INPUT) == expected


def test_save_recovery_text(tmp_path: Path) -> None:
    injector = TextInjector(recovery_dir=tmp_path)
    recovery_path = injector.save_recovery_text("Lost transcript test")
    assert recovery_path.is_file()
    assert recovery_path.read_text(encoding="utf-8") == "Lost transcript test"


def test_focus_mismatch_saves_recovery_file(tmp_path: Path) -> None:
    injector = TextInjector(recovery_dir=tmp_path)
    with patch("core.injector.win32gui.GetForegroundWindow", return_value=12345):
        with pytest.raises(InjectionError) as exc_info:
            injector.insert_text("Important speech", expected_hwnd=99999)

    assert exc_info.value.recovery_path is not None
    assert exc_info.value.recovery_path.read_text(encoding="utf-8") == "Important speech"


def test_clipboard_is_restored_after_insertion(tmp_path: Path) -> None:
    original = "Original clipboard content 123"
    _set_clipboard_text(original)

    injector = TextInjector(recovery_dir=tmp_path)
    with (
        patch.object(injector, "_validate_target_window", return_value=12345),
        patch("core.injector._send_ctrl_v") as mock_paste,
    ):
        injector.insert_text("Injected voice text", expected_hwnd=12345)

    mock_paste.assert_called_once()
    had_text, restored = _get_clipboard_text_backup()
    assert had_text is True
    assert restored == original


def test_clipboard_kept_when_restore_disabled(tmp_path: Path) -> None:
    _set_clipboard_text("Original clipboard content")

    injector = TextInjector(recovery_dir=tmp_path)
    with (
        patch.object(injector, "_validate_target_window", return_value=12345),
        patch("core.injector._send_ctrl_v") as mock_paste,
    ):
        injector.insert_text(
            "Kept transcript text",
            expected_hwnd=12345,
            restore_clipboard=False,
        )

    mock_paste.assert_called_once()
    had_text, current = _get_clipboard_text_backup()
    assert had_text is True
    assert current == "Kept transcript text"
