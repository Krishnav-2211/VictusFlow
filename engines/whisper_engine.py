"""Local Whisper CLI integration for VictusFlow."""

from __future__ import annotations

import logging
import re
import subprocess
import uuid
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)


class WhisperError(Exception):
    """Raised when Whisper execution fails or produces invalid output."""


@dataclass(frozen=True)
class TranscriptionResult:
    """Container for Whisper transcription output."""

    text: str
    raw_text: str
    audio_path: Path
    duration_seconds: float | None = None


def normalize_transcript(raw_text: str) -> str:
    """Trim leading/trailing whitespace and collapse duplicate whitespace."""
    return re.sub(r"\s+", " ", raw_text).strip()


class WhisperEngine:
    """On-demand wrapper around whisper-cli.exe."""

    def __init__(
        self,
        executable: Path,
        model: Path,
        threads: int = 8,
        language: str = "auto",
        timeout_seconds: int = 180,
        output_dir: Path | None = None,
    ) -> None:
        self.executable = Path(executable)
        self.model = Path(model)
        self.threads = threads
        self.language = language
        self.timeout_seconds = timeout_seconds
        self.output_dir = Path(output_dir) if output_dir else Path("storage/temp")

    def validate(self) -> None:
        """Verify executable and model files exist."""
        if not self.executable.is_file():
            raise WhisperError(f"Whisper executable not found: {self.executable}")
        if not self.model.is_file():
            raise WhisperError(f"Whisper model not found: {self.model}")

    def build_command(self, audio_path: Path, output_prefix: Path) -> list[str]:
        """Build subprocess argument list for whisper-cli.exe."""
        return [
            str(self.executable),
            "-m",
            str(self.model),
            "-f",
            str(audio_path),
            "-t",
            str(self.threads),
            "-l",
            self.language,
            "-nt",
            "-np",
            "-otxt",
            "-of",
            str(output_prefix),
        ]

    def transcribe(self, audio_path: Path) -> TranscriptionResult:
        """Run whisper-cli.exe on audio_path and return the transcription result."""
        self.validate()
        audio_path = Path(audio_path)
        if not audio_path.is_file():
            raise WhisperError(f"Audio file not found: {audio_path}")
        if audio_path.stat().st_size == 0:
            raise WhisperError(f"Audio file is empty: {audio_path}")

        self.output_dir.mkdir(parents=True, exist_ok=True)
        unique_id = uuid.uuid4().hex
        output_prefix = self.output_dir / f"whisper_{unique_id}"
        expected_txt = Path(f"{output_prefix}.txt")

        cmd = self.build_command(audio_path, output_prefix)
        logger.debug("Running Whisper command: %s", cmd)

        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

        try:
            completed = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout_seconds,
                shell=False,
                creationflags=creationflags,
            )
        except subprocess.TimeoutExpired as exc:
            raise WhisperError(
                f"Whisper timed out after {self.timeout_seconds} seconds."
            ) from exc
        except OSError as exc:
            raise WhisperError(f"Failed to launch Whisper executable: {exc}") from exc

        try:
            if completed.returncode != 0:
                stderr_preview = (completed.stderr or "").strip()
                stdout_preview = (completed.stdout or "").strip()
                detail = stderr_preview or stdout_preview or "No output captured."
                raise WhisperError(
                    f"Whisper exited with code {completed.returncode}: {detail}"
                )

            if expected_txt.is_file():
                raw_text = expected_txt.read_text(encoding="utf-8", errors="replace")
            else:
                # Fallback to stdout only if -otxt did not produce a file
                raw_text = completed.stdout or ""

            normalized = normalize_transcript(raw_text)
            return TranscriptionResult(
                text=normalized,
                raw_text=raw_text,
                audio_path=audio_path,
            )
        finally:
            if expected_txt.is_file():
                try:
                    expected_txt.unlink()
                except OSError as exc:
                    logger.warning("Failed to remove temporary transcript %s: %s", expected_txt, exc)
