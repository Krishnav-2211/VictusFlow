"""JSON-lines IPC bridge between Electron UI and VictusFlow Python core."""

from __future__ import annotations

import json
import logging
import os
import sys
import threading
import uuid
from pathlib import Path
from typing import Any

import win32gui

from core.audio import AudioError, save_wav
from core.config import ConfigError, Settings, ensure_user_config, load_settings
from core.history import HistoryStore
from core.hotkey import GlobalShortcutSet, PushToTalkHotkey
from core.injector import InjectionError, TextInjector
from core.processor import TextProcessor
from core.recorder import AudioRecorder, RecorderError, list_input_devices
from core.transcriber import Transcriber, TranscriptionError
from engines.ollama_engine import OllamaEngine
from core.whisper_locator import (
    autodetect_into_config,
    check_executable,
    check_model,
    run_executable_check,
    whisper_status,
)
from engines.whisper_engine import WhisperEngine

logging.basicConfig(level=logging.WARNING)
logger = logging.getLogger("victusflow.bridge")

# APP_ROOT holds files shipped with the app (default settings, bundled Whisper).
# DATA_ROOT holds the user's own files (settings, history, temp recordings).
# Running from source, both are the project folder. The installed app sets
# VICTUSFLOW_APP_ROOT / VICTUSFLOW_DATA_DIR so data lives in AppData.
APP_ROOT = Path(os.environ.get("VICTUSFLOW_APP_ROOT") or Path(__file__).resolve().parent)
DATA_ROOT = Path(os.environ.get("VICTUSFLOW_DATA_DIR") or APP_ROOT)
SEARCH_ROOTS = [DATA_ROOT] if DATA_ROOT == APP_ROOT else [DATA_ROOT, APP_ROOT]
CONFIG_PATH = DATA_ROOT / "config" / "settings.json"
DEFAULT_CONFIG_PATH = APP_ROOT / "config" / "settings.default.json"


class VictusBridge:
    """Runs push-to-talk engine and communicates with Electron via stdin/stdout JSON lines."""

    def __init__(self) -> None:
        ensure_user_config(CONFIG_PATH, DEFAULT_CONFIG_PATH)
        try:
            # First run (or broken paths): look for whisper-cli.exe and a model automatically.
            autodetect_into_config(CONFIG_PATH, SEARCH_ROOTS)
        except Exception:
            logger.exception("Whisper auto-detect failed")
        self.settings: Settings = load_settings(CONFIG_PATH, DATA_ROOT)
        self.settings.temp_dir.mkdir(parents=True, exist_ok=True)
        self.history = HistoryStore(DATA_ROOT / "storage" / "history.json")

        self._write_lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._is_processing = False
        self._stop_event = threading.Event()

        self.recorder = AudioRecorder(
            sample_rate=self.settings.audio.sample_rate,
            channels=self.settings.audio.channels,
            device=self.settings.audio.device,
            on_level=self._on_audio_level,
        )
        self.engine = WhisperEngine(
            executable=self.settings.whisper.executable,
            model=self.settings.whisper.model,
            threads=self.settings.whisper.threads,
            language=self.settings.whisper.language,
            timeout_seconds=self.settings.whisper.timeout_seconds,
            output_dir=self.settings.temp_dir,
        )
        self.transcriber = Transcriber(self.engine)
        self.processor = self._build_processor(self.settings)
        self.injector = TextInjector(recovery_dir=self.settings.temp_dir)
        self.hotkey = PushToTalkHotkey(
            hotkey_str=self.settings.hotkey.default,
            on_activate=self._on_hotkey_press,
            on_deactivate=self._on_hotkey_release,
            on_lock=self._on_hotkey_lock,
            double_tap_lock=self.settings.hotkey.double_tap_lock,
        )
        self.transform_shortcuts = GlobalShortcutSet(
            {
                self.settings.transforms.prompt_hotkey: lambda: self._on_transform("prompt"),
                self.settings.transforms.polish_hotkey: lambda: self._on_transform("polish"),
                self.settings.transforms.email_hotkey: lambda: self._on_transform("email"),
            }
        )

    def _build_processor(self, settings: Settings) -> TextProcessor:
        ollama = (
            OllamaEngine(
                base_url=settings.llm.base_url,
                model=settings.llm.model,
                timeout_seconds=settings.llm.timeout_seconds,
            )
            if settings.llm.enabled
            else None
        )
        return TextProcessor(
            enabled=settings.llm.enabled,
            mode=settings.llm.mode,
            ollama_engine=ollama,
        )

    def _on_audio_level(self, level: float) -> None:
        self.emit({"event": "level", "v": round(float(level), 3)})

    def emit(self, payload: dict[str, Any]) -> None:
        """Write a single JSON line to stdout."""
        line = json.dumps(payload, ensure_ascii=False)
        with self._write_lock:
            sys.stdout.write(line + "\n")
            sys.stdout.flush()

    WHISPER_NOT_READY = "Whisper is not set up yet. Open Settings > Voice & Whisper."

    def _whisper_ready(self) -> bool:
        if whisper_status(self._read_raw_settings().get("whisper", {}), SEARCH_ROOTS)["ready"]:
            return True
        self.emit({"event": "status", "state": "error", "message": self.WHISPER_NOT_READY})
        return False

    def _on_hotkey_press(self) -> None:
        if not self.recorder.is_recording and not self._whisper_ready():
            return
        with self._state_lock:
            if self.recorder.is_recording or self._is_processing:
                return
            try:
                self.recorder.start()
            except RecorderError as exc:
                self.emit({"event": "status", "state": "error", "message": str(exc)})
                return

        self.emit({"event": "status", "state": "listening", "locked": False, "message": "Listening..."})

    def _on_hotkey_lock(self) -> None:
        if not self.recorder.is_recording and not self._whisper_ready():
            return
        with self._state_lock:
            if not self.recorder.is_recording:
                if self._is_processing:
                    return
                try:
                    self.recorder.start()
                except RecorderError as exc:
                    self.emit({"event": "status", "state": "error", "message": str(exc)})
                    return

        self.emit({"event": "status", "state": "listening", "locked": True, "message": "Hands-free..."})

    def _on_transform(self, kind: str) -> None:
        if not self.settings.transforms.enabled:
            return
        with self._state_lock:
            if self.recorder.is_recording or self._is_processing:
                return
            self._is_processing = True

        self.emit({"event": "status", "state": "processing", "message": f"Transforming ({kind})..."})
        try:
            selected, hwnd, had_prev, prev_text = self.injector.capture_selected_text()
            res = self.processor.transform(selected, kind)
            if res.fallback_used and res.error:
                self.injector.replace_selected_text(
                    selected, hwnd, had_prev, prev_text,
                    restore_clipboard=self.settings.transcription.restore_clipboard,
                )
                self.emit({"event": "status", "state": "error", "message": res.error})
            else:
                self.injector.replace_selected_text(
                    res.text, hwnd, had_prev, prev_text,
                    restore_clipboard=self.settings.transcription.restore_clipboard,
                )
                self.emit({"event": "status", "state": "idle", "message": "Ready"})
        except InjectionError as exc:
            self.emit({"event": "status", "state": "error", "message": str(exc)})
        except Exception as exc:
            logger.exception("Transform error")
            self.emit({"event": "status", "state": "error", "message": str(exc)})
        finally:
            with self._state_lock:
                self._is_processing = False

    def _on_hotkey_release(self) -> None:
        if not self.recorder.is_recording:
            return

        target_hwnd = win32gui.GetForegroundWindow() or None

        try:
            recording = self.recorder.stop()
        except Exception as exc:
            self.emit({"event": "status", "state": "error", "message": str(exc)})
            return

        if (
            recording.audio.size == 0
            or recording.duration_seconds < self.settings.audio.min_duration_seconds
        ):
            self.emit({"event": "status", "state": "idle", "message": "Recording too short."})
            return

        with self._state_lock:
            if self._is_processing:
                return
            self._is_processing = True

        self.emit(
            {
                "event": "status",
                "state": "processing",
                "message": f"Transcribing {recording.duration_seconds:.1f}s...",
            }
        )

        wav_path = self.settings.temp_dir / f"recording_{uuid.uuid4().hex}.wav"
        transcription_succeeded = False

        try:
            save_wav(
                audio=recording.audio,
                file_path=wav_path,
                sample_rate=self.settings.audio.sample_rate,
                channels=self.settings.audio.channels,
                sample_width=self.settings.audio.sample_width,
            )

            result = self.transcriber.transcribe_file(wav_path)
            transcription_succeeded = True

            processed = self.processor.process(result.text)
            final_text = processed.text

            if self.settings.transcription.auto_insert:
                self.injector.insert_text(
                    final_text,
                    expected_hwnd=target_hwnd,
                    restore_clipboard=self.settings.transcription.restore_clipboard,
                )

            entry = self.history.add(
                text=final_text,
                raw_text=result.raw_text.strip(),
                duration_seconds=recording.duration_seconds,
                mode=processed.mode,
                language=self.settings.whisper.language,
            )
            self.emit({"event": "transcript", "entry": entry, "fallback": processed.fallback_used})
            self.emit({"event": "status", "state": "idle", "message": "Ready"})

        except (AudioError, TranscriptionError) as exc:
            self.emit({"event": "status", "state": "error", "message": str(exc)})
        except InjectionError as exc:
            self.emit({"event": "status", "state": "error", "message": str(exc)})
        except Exception as exc:
            logger.exception("Bridge pipeline error")
            self.emit({"event": "status", "state": "error", "message": str(exc)})
        finally:
            if transcription_succeeded and self.settings.transcription.delete_audio_after_success:
                if wav_path.is_file():
                    wav_path.unlink(missing_ok=True)
            elif not transcription_succeeded and not self.settings.transcription.preserve_audio_on_error:
                if wav_path.is_file():
                    wav_path.unlink(missing_ok=True)

            with self._state_lock:
                self._is_processing = False

    def _read_raw_settings(self) -> dict[str, Any]:
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))

    def _sync_engine_paths(self) -> None:
        self.engine.executable = Path(self.settings.whisper.executable)
        self.engine.model = Path(self.settings.whisper.model)

    @staticmethod
    def _normalize_whisper_patch(patch: dict[str, Any]) -> None:
        """Clean pasted paths: strip quotes, expand %VARS%, turn a folder into the file inside it."""
        whisper = patch.get("whisper")
        if not isinstance(whisper, dict):
            return
        for key, checker in (("executable", check_executable), ("model", check_model)):
            if key in whisper:
                whisper[key] = checker(whisper[key]).path

    def _apply_settings_update(self, patch: dict[str, Any]) -> dict[str, Any]:
        self._normalize_whisper_patch(patch)
        raw = self._read_raw_settings()
        for key, value in patch.items():
            if isinstance(value, dict) and isinstance(raw.get(key), dict):
                raw[key].update(value)
            else:
                raw[key] = value

        CONFIG_PATH.write_text(json.dumps(raw, indent=2), encoding="utf-8")
        self.settings = load_settings(CONFIG_PATH, DATA_ROOT)

        self.recorder.device = self.settings.audio.device
        self._sync_engine_paths()
        self.engine.language = self.settings.whisper.language
        self.engine.threads = self.settings.whisper.threads
        self.hotkey.double_tap_lock = self.settings.hotkey.double_tap_lock
        self.processor = self._build_processor(self.settings)
        return raw

    def _detect_whisper(self) -> dict[str, Any]:
        """Auto-detect button: replace the paths with whatever was found."""
        changed = autodetect_into_config(CONFIG_PATH, SEARCH_ROOTS, force=True)
        self.settings = load_settings(CONFIG_PATH, DATA_ROOT)
        self._sync_engine_paths()
        raw = self._read_raw_settings()
        status = whisper_status(raw.get("whisper", {}), SEARCH_ROOTS)
        return {"settings": raw, "status": status, "changed": changed}

    def _test_whisper(self) -> dict[str, Any]:
        raw = self._read_raw_settings().get("whisper", {})
        status = whisper_status(raw, SEARCH_ROOTS)
        if not status["model"]["ok"]:
            return {"ok": False, "message": "Model: " + status["model"]["message"]}
        result = run_executable_check(status["executable"]["path"])
        return {"ok": result.ok, "message": result.message}

    def _handle_command(self, cmd_obj: dict[str, Any]) -> None:
        req_id = cmd_obj.get("req_id")
        cmd = cmd_obj.get("cmd")

        try:
            if cmd == "get_settings":
                data: Any = self._read_raw_settings()
            elif cmd == "update_settings":
                data = self._apply_settings_update(cmd_obj.get("settings", {}))
            elif cmd == "whisper_status":
                data = whisper_status(self._read_raw_settings().get("whisper", {}), SEARCH_ROOTS)
            elif cmd == "detect_whisper":
                data = self._detect_whisper()
            elif cmd == "test_whisper":
                data = self._test_whisper()
            elif cmd == "get_history":
                data = self.history.list()
            elif cmd == "delete_history":
                data = self.history.delete(str(cmd_obj.get("id", "")))
            elif cmd == "clear_history":
                self.history.clear()
                data = True
            elif cmd == "list_devices":
                data = list_input_devices()
            elif cmd == "shutdown":
                self._stop_event.set()
                data = True
            else:
                raise ValueError(f"Unknown command: {cmd}")

            self.emit({"req_id": req_id, "ok": True, "data": data})
        except Exception as exc:
            self.emit({"req_id": req_id, "ok": False, "error": str(exc)})

    def run(self) -> None:
        self.hotkey.start()
        self.transform_shortcuts.start()
        self.emit(
            {
                "event": "ready",
                "settings": self._read_raw_settings(),
                "whisper": whisper_status(self._read_raw_settings().get("whisper", {}), SEARCH_ROOTS),
                "history": self.history.list(),
            }
        )

        try:
            for line in sys.stdin:
                if self._stop_event.is_set():
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    cmd_obj = json.loads(line)
                    self._handle_command(cmd_obj)
                except json.JSONDecodeError as exc:
                    self.emit({"ok": False, "error": f"Invalid JSON: {exc}"})
                if self._stop_event.is_set():
                    break
        finally:
            self.transform_shortcuts.stop()
            self.hotkey.stop()
            if self.recorder.is_recording:
                self.recorder.abort()


def main() -> int:
    # The UI talks to us in UTF-8 JSON. Without this, Windows may use a legacy code page
    # for the pipes and break non-English text (for example Hindi transcripts).
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    try:
        bridge = VictusBridge()
    except ConfigError as exc:
        sys.stdout.write(json.dumps({"event": "fatal", "error": str(exc)}) + "\n")
        sys.stdout.flush()
        return 1

    bridge.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
