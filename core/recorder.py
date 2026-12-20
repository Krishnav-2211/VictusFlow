"""Microphone audio capture for VictusFlow."""

from __future__ import annotations

import logging
import math
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np
import sounddevice as sd

from core.audio import resample_audio, to_mono

logger = logging.getLogger(__name__)


class RecorderError(Exception):
    """Raised when microphone initialization or recording fails."""


@dataclass(frozen=True)
class RecordingResult:
    """Captured mono int16 audio buffer and metadata."""

    audio: np.ndarray
    sample_rate: int
    duration_seconds: float


def list_input_devices() -> list[dict[str, Any]]:
    """Return available audio input devices."""
    try:
        devices = sd.query_devices()
    except Exception as exc:
        raise RecorderError(f"Failed to query audio devices: {exc}") from exc

    result: list[dict[str, Any]] = []
    for idx, dev in enumerate(devices):
        if dev.get("max_input_channels", 0) > 0:
            result.append(
                {
                    "index": idx,
                    "name": dev.get("name", f"Device {idx}"),
                    "max_input_channels": dev.get("max_input_channels", 0),
                    "default_samplerate": dev.get("default_samplerate", 16000),
                }
            )
    return result


class AudioRecorder:
    """Thread-safe push-to-talk microphone recorder."""

    def __init__(
        self,
        sample_rate: int = 16000,
        channels: int = 1,
        device: int | str | None = None,
        on_level: Callable[[float], None] | None = None,
    ) -> None:
        self.target_sample_rate = sample_rate
        self.channels = channels
        self.device = device
        self.on_level = on_level

        self._lock = threading.Lock()
        self._frames: list[np.ndarray] = []
        self._stream: sd.InputStream | None = None
        self._capture_sample_rate: int = sample_rate
        self._is_recording = False
        self._latest_level: float = 0.0
        self._level_event = threading.Event()
        self._level_stop = threading.Event()
        self._level_thread: threading.Thread | None = None

    @property
    def is_recording(self) -> bool:
        with self._lock:
            return self._is_recording

    def _resolve_capture_rate(self) -> int:
        """Use target_sample_rate if supported by device, otherwise device default."""
        try:
            sd.check_input_settings(
                device=self.device,
                channels=self.channels,
                dtype="int16",
                samplerate=self.target_sample_rate,
            )
            return self.target_sample_rate
        except Exception:
            dev_info = sd.query_devices(self.device, kind="input")
            fallback_rate = int(round(float(dev_info.get("default_samplerate", 44100))))
            logger.info(
                "Device does not support %d Hz natively; capturing at %d Hz and resampling.",
                self.target_sample_rate,
                fallback_rate,
            )
            return fallback_rate

    def _level_worker(self) -> None:
        """Emit latest audio level at most ~30 times per second off the audio thread."""
        min_interval = 1.0 / 30.0
        last_sent = 0.0
        while not self._level_stop.is_set():
            triggered = self._level_event.wait(timeout=0.05)
            if self._level_stop.is_set():
                break
            if not triggered:
                continue
            self._level_event.clear()

            now = time.monotonic()
            elapsed = now - last_sent
            if elapsed < min_interval:
                if self._level_stop.wait(timeout=min_interval - elapsed):
                    break
                now = time.monotonic()

            if self.on_level is not None and self._is_recording:
                level = self._latest_level
                try:
                    self.on_level(level)
                except Exception as exc:
                    logger.warning("on_level callback failed: %s", exc)
                last_sent = now

    def _audio_callback(
        self,
        indata: np.ndarray,
        frames: int,
        time_info: Any,
        status: sd.CallbackFlags,
    ) -> None:
        if status:
            logger.warning("Audio input status flag: %s", status)
        with self._lock:
            if not self._is_recording:
                return
            self._frames.append(indata.copy())

        if self.on_level is not None and indata.size > 0:
            samples = indata.astype(np.float32) / 32768.0
            rms = float(np.sqrt(np.mean(samples * samples)))
            db = 20.0 * math.log10(max(rms, 1e-6))
            level = max(0.0, min(1.0, (db + 55.0) / 45.0))
            self._latest_level = level
            self._level_event.set()

    def start(self) -> None:
        """Start capturing audio from the microphone."""
        with self._lock:
            if self._is_recording:
                return
            self._frames = []

        try:
            input_devices = list_input_devices()
            if not input_devices:
                raise RecorderError("No microphone input devices detected.")

            self._capture_sample_rate = self._resolve_capture_rate()
            stream = sd.InputStream(
                samplerate=self._capture_sample_rate,
                channels=self.channels,
                dtype="int16",
                device=self.device,
                callback=self._audio_callback,
            )
            with self._lock:
                self._stream = stream
                self._is_recording = True
                self._latest_level = 0.0
                self._level_stop.clear()
                self._level_event.clear()
                if self.on_level is not None:
                    self._level_thread = threading.Thread(target=self._level_worker, daemon=True)
                    self._level_thread.start()

            try:
                stream.start()
            except Exception:
                with self._lock:
                    self._stream = None
                    self._is_recording = False
                try:
                    stream.close()
                except Exception:
                    pass
                raise
        except RecorderError:
            raise
        except Exception as exc:
            raise RecorderError(f"Failed to start microphone recording: {exc}") from exc

    def stop(self) -> RecordingResult:
        """Stop recording, release the microphone, and return the captured audio."""
        with self._lock:
            stream = self._stream
            self._stream = None
            self._is_recording = False
            frames = list(self._frames)
            self._frames = []
            capture_rate = self._capture_sample_rate
            level_thread = self._level_thread
            self._level_thread = None

        self._level_stop.set()
        self._level_event.set()
        if level_thread is not None and level_thread.is_alive():
            level_thread.join(timeout=0.3)

        if self.on_level is not None:
            try:
                self.on_level(0.0)
            except Exception as exc:
                logger.warning("on_level reset callback failed: %s", exc)

        if stream is not None:
            try:
                stream.stop()
            except Exception as exc:
                logger.warning("Error stopping audio stream: %s", exc)
            finally:
                try:
                    stream.close()
                except Exception as exc:
                    logger.warning("Error closing audio stream: %s", exc)

        if not frames:
            return RecordingResult(
                audio=np.empty(0, dtype=np.int16),
                sample_rate=self.target_sample_rate,
                duration_seconds=0.0,
            )

        raw_audio = np.concatenate(frames, axis=0)
        mono = to_mono(raw_audio)

        if capture_rate != self.target_sample_rate:
            mono = resample_audio(mono, capture_rate, self.target_sample_rate)

        duration = mono.shape[0] / float(self.target_sample_rate)
        return RecordingResult(
            audio=mono,
            sample_rate=self.target_sample_rate,
            duration_seconds=duration,
        )

    def abort(self) -> None:
        """Force-stop and release microphone resources without raising."""
        try:
            self.stop()
        except Exception as exc:
            logger.warning("Error during recorder abort: %s", exc)
