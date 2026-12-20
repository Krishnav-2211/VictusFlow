"""VictusFlow v0.1 — Local, privacy-focused push-to-talk voice typing engine."""

from __future__ import annotations

import logging
import signal
import sys
import threading
import time
import uuid
from pathlib import Path

import win32gui

from core.audio import AudioError, save_wav
from core.config import ConfigError, Settings, ensure_user_config, load_settings, whisper_problem
from core.hotkey import PushToTalkHotkey
from core.injector import InjectionError, TextInjector
from core.processor import TextProcessor
from core.recorder import AudioRecorder, RecorderError
from core.transcriber import Transcriber, TranscriptionError
from core.whisper_locator import autodetect_into_config
from engines.ollama_engine import OllamaEngine
from engines.whisper_engine import WhisperEngine

logging.basicConfig(
    level=logging.WARNING,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("victusflow")


class VictusFlowApp:
    """Coordinates push-to-talk recording, local Whisper transcription, and text insertion."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.settings.temp_dir.mkdir(parents=True, exist_ok=True)

        self.recorder = AudioRecorder(
            sample_rate=settings.audio.sample_rate,
            channels=settings.audio.channels,
            device=settings.audio.device,
        )
        self.engine = WhisperEngine(
            executable=settings.whisper.executable,
            model=settings.whisper.model,
            threads=settings.whisper.threads,
            language=settings.whisper.language,
            timeout_seconds=settings.whisper.timeout_seconds,
            output_dir=settings.temp_dir,
        )
        self.transcriber = Transcriber(self.engine)
        ollama_engine = (
            OllamaEngine(
                base_url=settings.llm.base_url,
                model=settings.llm.model,
                timeout_seconds=settings.llm.timeout_seconds,
            )
            if settings.llm.enabled
            else None
        )
        self.processor = TextProcessor(
            enabled=settings.llm.enabled,
            mode=settings.llm.mode,
            ollama_engine=ollama_engine,
        )
        self.injector = TextInjector(recovery_dir=settings.temp_dir)
        self.hotkey = PushToTalkHotkey(
            hotkey_str=settings.hotkey.default,
            on_activate=self._on_hotkey_press,
            on_deactivate=self._on_hotkey_release,
        )

        self._state_lock = threading.Lock()
        self._is_processing = False
        self._stop_event = threading.Event()

    def _on_hotkey_press(self) -> None:
        with self._state_lock:
            if self.recorder.is_recording or self._is_processing:
                return
            try:
                self.recorder.start()
            except RecorderError as exc:
                print(f"[ERROR] Microphone failure: {exc}", flush=True)
                return

        print("\n[LISTENING] Recording started...", flush=True)

    def _on_hotkey_release(self) -> None:
        if not self.recorder.is_recording:
            return

        target_hwnd = win32gui.GetForegroundWindow() or None

        try:
            recording = self.recorder.stop()
        except Exception as exc:
            print(f"[ERROR] Failed to stop recording: {exc}", flush=True)
            return

        if (
            recording.audio.size == 0
            or recording.duration_seconds < self.settings.audio.min_duration_seconds
        ):
            print("[SKIPPED] Recording was empty or too short.", flush=True)
            return

        with self._state_lock:
            if self._is_processing:
                print("[SKIPPED] Previous transcription is still processing.", flush=True)
                return
            self._is_processing = True

        print(
            f"[PROCESSING] Transcribing {recording.duration_seconds:.2f}s of audio...",
            flush=True,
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

            if self.settings.llm.enabled and self.settings.llm.mode != "raw":
                print(
                    f"[PROCESSING] Formatting transcript with {self.settings.llm.model}...",
                    flush=True,
                )
            processed = self.processor.process(result.text)
            if processed.fallback_used:
                print(
                    f"[WARNING] LLM formatting skipped ({processed.error}); using raw transcript.",
                    flush=True,
                )
            final_text = processed.text

            if self.settings.transcription.auto_insert:
                self.injector.insert_text(
                    final_text,
                    expected_hwnd=target_hwnd,
                    restore_clipboard=self.settings.transcription.restore_clipboard,
                )
                print(f"[COMPLETED] Inserted: {final_text}", flush=True)
            else:
                print(f"[COMPLETED] Transcript: {final_text}", flush=True)

        except AudioError as exc:
            print(f"[ERROR] Audio processing failed: {exc}", flush=True)
        except TranscriptionError as exc:
            print(f"[ERROR] Transcription failed: {exc}", flush=True)
            if self.settings.transcription.preserve_audio_on_error and wav_path.is_file():
                print(f"[INFO] Audio preserved for recovery at: {wav_path}", flush=True)
        except InjectionError as exc:
            print(f"[WARNING] {exc}", flush=True)
            if exc.recovery_path:
                print(f"[INFO] Transcript preserved at: {exc.recovery_path}", flush=True)
        except Exception as exc:
            logger.exception("Unexpected error during transcription pipeline")
            print(f"[ERROR] Unexpected failure: {exc}", flush=True)
        finally:
            if transcription_succeeded and self.settings.transcription.delete_audio_after_success:
                self._safe_delete(wav_path)
            elif not transcription_succeeded and not self.settings.transcription.preserve_audio_on_error:
                self._safe_delete(wav_path)

            with self._state_lock:
                self._is_processing = False

    @staticmethod
    def _safe_delete(path: Path) -> None:
        if path.is_file():
            try:
                path.unlink()
            except OSError as exc:
                logger.warning("Could not delete temporary file %s: %s", path, exc)

    def run(self) -> None:
        """Start the global hotkey listener and block until interrupted."""
        print(f"{self.settings.application.name} v{self.settings.application.version}", flush=True)
        print("-" * 24, flush=True)
        print(f"Hotkey:   {self.settings.hotkey.default.upper()} (hold to speak)", flush=True)
        print(f"Language: {self.settings.whisper.language}", flush=True)
        print(f"Threads:  {self.settings.whisper.threads}", flush=True)
        llm_status = (
            f"{self.settings.llm.model} ({self.settings.llm.mode})"
            if self.settings.llm.enabled
            else "disabled (raw)"
        )
        print(f"LLM:      {llm_status}", flush=True)
        print("Status:   Ready (Press Ctrl+C in this console to exit)", flush=True)

        self.hotkey.start()
        try:
            while not self._stop_event.is_set():
                time.sleep(0.2)
        except KeyboardInterrupt:
            pass
        finally:
            self.shutdown()

    def shutdown(self) -> None:
        """Release hotkey hook and microphone resources cleanly."""
        self._stop_event.set()
        self.hotkey.stop()
        if self.recorder.is_recording:
            self.recorder.abort()
        print("\nVictusFlow stopped.", flush=True)


def main() -> int:
    root = Path(__file__).resolve().parent
    config_path = root / "config" / "settings.json"
    try:
        ensure_user_config(config_path)
        autodetect_into_config(config_path, root)
        settings = load_settings()
    except ConfigError as exc:
        print(f"[CONFIGURATION ERROR] {exc}", file=sys.stderr)
        return 1

    problem = whisper_problem(settings)
    if problem:
        print(f"[SETUP NEEDED] {problem}", file=sys.stderr)
        print("Set the Whisper paths in config/settings.json (or in the app's Settings).", file=sys.stderr)
        return 1

    app = VictusFlowApp(settings)

    def _handle_signal(signum: int, frame: object) -> None:
        app._stop_event.set()

    signal.signal(signal.SIGINT, _handle_signal)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle_signal)

    app.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
