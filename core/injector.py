"""Windows clipboard-based text insertion with backup and error recovery."""

from __future__ import annotations

import ctypes
import logging
import os
import time
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

import pywintypes
import win32clipboard
import win32con
import win32gui
import win32process

logger = logging.getLogger(__name__)

# Windows SendInput structures
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12
VK_C = 0x43
VK_V = 0x56
VK_LWIN = 0x5B
VK_RWIN = 0x5C
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", MOUSEINPUT),
        ("ki", KEYBDINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("union", _INPUT_UNION)]


class InjectionError(Exception):
    """Raised when text cannot be safely inserted into the active window."""

    def __init__(self, message: str, recovery_path: Path | None = None) -> None:
        super().__init__(message)
        self.recovery_path = recovery_path


def _is_process_elevated_or_protected(pid: int) -> bool:
    """Best-effort check whether target PID is inaccessible (e.g. elevated UIPI)."""
    handle = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        err = ctypes.get_last_error()
        # ERROR_ACCESS_DENIED (5) often indicates an elevated/protected process
        return err == 5
    ctypes.windll.kernel32.CloseHandle(handle)
    return False


def _open_clipboard_with_retry(retries: int = 5, delay: float = 0.025) -> None:
    for attempt in range(retries):
        try:
            win32clipboard.OpenClipboard()
            return
        except pywintypes.error:
            if attempt == retries - 1:
                raise
            time.sleep(delay)


def _get_clipboard_text_backup() -> tuple[bool, str | None]:
    """Return (had_unicode_text, text_value) from the Windows clipboard."""
    _open_clipboard_with_retry()
    try:
        if win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
            data = win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
            return True, str(data) if data is not None else ""
        return False, None
    finally:
        win32clipboard.CloseClipboard()


def _set_clipboard_text(text: str) -> None:
    _open_clipboard_with_retry()
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text)
    finally:
        win32clipboard.CloseClipboard()


def _restore_clipboard(had_text: bool, previous_text: str | None) -> None:
    try:
        _open_clipboard_with_retry()
        try:
            win32clipboard.EmptyClipboard()
            if had_text and previous_text is not None:
                win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, previous_text)
        finally:
            win32clipboard.CloseClipboard()
    except Exception as exc:
        logger.warning("Failed to restore clipboard contents: %s", exc)


def _make_key_input(vk: int, key_up: bool = False) -> INPUT:
    flags = KEYEVENTF_KEYUP if key_up else 0
    return INPUT(
        type=INPUT_KEYBOARD,
        union=_INPUT_UNION(
            ki=KEYBDINPUT(wVk=vk, wScan=0, dwFlags=flags, time=0, dwExtraInfo=0)
        ),
    )


def _send_ctrl_combo(vk: int) -> None:
    """Release Shift/Alt/Win if still held from hotkey, then send Ctrl+<vk>."""
    events: list[INPUT] = []
    for mod_vk in (VK_SHIFT, VK_MENU, VK_LWIN, VK_RWIN):
        if ctypes.windll.user32.GetAsyncKeyState(mod_vk) & 0x8000:
            events.append(_make_key_input(mod_vk, key_up=True))

    events.extend(
        [
            _make_key_input(VK_CONTROL, key_up=False),
            _make_key_input(vk, key_up=False),
            _make_key_input(vk, key_up=True),
            _make_key_input(VK_CONTROL, key_up=True),
        ]
    )

    arr = (INPUT * len(events))(*events)
    sent = ctypes.windll.user32.SendInput(len(events), arr, ctypes.sizeof(INPUT))
    if sent != len(events):
        raise OSError(f"SendInput sent {sent}/{len(events)} events.")


def _send_ctrl_v() -> None:
    _send_ctrl_combo(VK_V)


def _send_ctrl_c() -> None:
    _send_ctrl_combo(VK_C)


class TextInjector:
    """Inserts transcribed text into the currently focused Windows application."""

    def __init__(self, recovery_dir: Path | None = None) -> None:
        self.recovery_dir = Path(recovery_dir) if recovery_dir else Path("storage/temp")
        self._own_pid = os.getpid()

    def save_recovery_text(self, text: str) -> Path:
        """Persist transcript to a timestamped recovery file."""
        self.recovery_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        recovery_path = self.recovery_dir / f"recovered_transcript_{stamp}.txt"
        recovery_path.write_text(text, encoding="utf-8")
        return recovery_path

    def _validate_target_window(self, expected_hwnd: int | None = None) -> int:
        hwnd = win32gui.GetForegroundWindow()
        if not hwnd:
            raise RuntimeError("No active foreground window found.")

        if expected_hwnd is not None and hwnd != expected_hwnd:
            raise RuntimeError("Active window focus changed before text insertion.")

        console_hwnd = ctypes.windll.kernel32.GetConsoleWindow()
        if console_hwnd and hwnd == console_hwnd:
            raise RuntimeError("Refusing to insert text into VictusFlow's own console window.")

        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        if pid == self._own_pid:
            raise RuntimeError("Refusing to insert text into VictusFlow's own window.")

        if _is_process_elevated_or_protected(pid):
            title = win32gui.GetWindowText(hwnd) or f"PID {pid}"
            raise RuntimeError(
                f"Target window '{title}' appears elevated (Administrator). "
                "Windows UIPI blocks simulated input from non-elevated processes."
            )

        return hwnd

    def insert_text(
        self,
        text: str,
        expected_hwnd: int | None = None,
        restore_clipboard: bool = True,
    ) -> None:
        """Insert text at the active cursor via clipboard + Ctrl+V, optionally restoring clipboard."""
        if not text:
            return

        try:
            self._validate_target_window(expected_hwnd=expected_hwnd)
        except Exception as exc:
            recovery = self.save_recovery_text(text)
            raise InjectionError(str(exc), recovery_path=recovery) from exc

        had_text = False
        previous_text: str | None = None
        clipboard_modified = False

        try:
            if restore_clipboard:
                had_text, previous_text = _get_clipboard_text_backup()
            _set_clipboard_text(text)
            clipboard_modified = True
            time.sleep(0.03)

            # Re-verify focus hasn't shifted to our own window right before pasting
            self._validate_target_window(expected_hwnd=expected_hwnd)
            _send_ctrl_v()
            time.sleep(0.10)
        except Exception as exc:
            recovery = self.save_recovery_text(text)
            raise InjectionError(
                f"Text insertion failed: {exc}",
                recovery_path=recovery,
            ) from exc
        finally:
            if clipboard_modified and restore_clipboard:
                _restore_clipboard(had_text, previous_text)

    def capture_selected_text(self) -> tuple[str, int, bool, str | None]:
        """Copy currently selected text via Ctrl+C; returns (text, hwnd, had_prev, prev_text)."""
        hwnd = self._validate_target_window()
        had_text, previous_text = _get_clipboard_text_backup()

        try:
            _open_clipboard_with_retry()
            try:
                win32clipboard.EmptyClipboard()
            finally:
                win32clipboard.CloseClipboard()

            _send_ctrl_c()
            time.sleep(0.08)

            _, copied = _get_clipboard_text_backup()
            selected = (copied or "").strip()
            if not selected:
                _restore_clipboard(had_text, previous_text)
                raise InjectionError("No text selected.")
            return selected, hwnd, had_text, previous_text
        except InjectionError:
            raise
        except Exception as exc:
            _restore_clipboard(had_text, previous_text)
            raise InjectionError(f"Failed to read selected text: {exc}") from exc

    def replace_selected_text(
        self,
        new_text: str,
        hwnd: int,
        had_prev: bool,
        prev_text: str | None,
        restore_clipboard: bool = True,
    ) -> None:
        """Paste transformed text into hwnd and restore original clipboard if configured."""
        try:
            self._validate_target_window(expected_hwnd=hwnd)
            _set_clipboard_text(new_text)
            time.sleep(0.03)
            self._validate_target_window(expected_hwnd=hwnd)
            _send_ctrl_v()
            time.sleep(0.10)
        except Exception as exc:
            recovery = self.save_recovery_text(new_text)
            raise InjectionError(f"Text replacement failed: {exc}", recovery_path=recovery) from exc
        finally:
            if restore_clipboard:
                _restore_clipboard(had_prev, prev_text)
