"""Transcription coordinator for VictusFlow."""

from __future__ import annotations

import logging
import threading
from pathlib import Path

from engines.whisper_engine import TranscriptionResult, WhisperEngine, WhisperError

logger = logging.getLogger(__name__)


class TranscriptionError(Exception):
    """Raised when transcription coordination fails."""


class Transcriber:
    """Coordinates on-demand transcription and prevents concurrent runs."""

    def __init__(self, engine: WhisperEngine) -> None:
        self.engine = engine
        self._lock = threading.Lock()

    @property
    def is_busy(self) -> bool:
        return self._lock.locked()

    def transcribe_file(self, audio_path: Path) -> TranscriptionResult:
        """Transcribe an audio file using the configured engine."""
        if not self._lock.acquire(blocking=False):
            raise TranscriptionError("A transcription is already in progress.")

        try:
            result = self.engine.transcribe(audio_path)
            if not result.text:
                raise TranscriptionError("Transcription returned empty text (no speech detected).")
            return result
        except WhisperError as exc:
            raise TranscriptionError(str(exc)) from exc
        finally:
            self._lock.release()
