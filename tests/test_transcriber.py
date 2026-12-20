"""Tests for WhisperEngine and Transcriber."""

import subprocess
import threading
import time
from pathlib import Path

import pytest

import shutil

from core.config import load_settings, whisper_problem
from core.transcriber import Transcriber, TranscriptionError
from engines.whisper_engine import TranscriptionResult, WhisperEngine, WhisperError, normalize_transcript


def test_normalize_transcript() -> None:
    assert normalize_transcript("  Hello,   world! \n\t This is   a test. ") == "Hello, world! This is a test."


def test_whisper_engine_missing_paths_raise(tmp_path: Path) -> None:
    engine = WhisperEngine(
        executable=tmp_path / "missing.exe",
        model=tmp_path / "missing.bin",
    )
    with pytest.raises(WhisperError):
        engine.validate()


def test_transcriber_prevents_concurrent_runs(tmp_path: Path) -> None:
    class SlowEngine:
        def transcribe(self, audio_path: Path) -> TranscriptionResult:
            time.sleep(0.2)
            return TranscriptionResult(text="hello", raw_text="hello", audio_path=audio_path)

    transcriber = Transcriber(SlowEngine())  # type: ignore[arg-type]
    dummy_wav = tmp_path / "a.wav"
    dummy_wav.write_bytes(b"RIFF")

    errors: list[Exception] = []
    results: list[TranscriptionResult] = []

    def worker() -> None:
        try:
            results.append(transcriber.transcribe_file(dummy_wav))
        except Exception as exc:
            errors.append(exc)

    t1 = threading.Thread(target=worker)
    t2 = threading.Thread(target=worker)
    t1.start()
    time.sleep(0.05)
    t2.start()
    t1.join()
    t2.join()

    assert len(results) == 1
    assert len(errors) == 1
    assert isinstance(errors[0], TranscriptionError)


def _can_run_whisper_integration() -> bool:
    """Needs Whisper set up, plus PowerShell speech synthesis and ffmpeg to make a test WAV."""
    try:
        whisper_ready = whisper_problem(load_settings()) is None
    except Exception:
        whisper_ready = False
    return whisper_ready and shutil.which("ffmpeg") is not None and shutil.which("powershell") is not None


@pytest.mark.skipif(
    not _can_run_whisper_integration(),
    reason="Needs Whisper configured, ffmpeg and PowerShell (Windows)",
)
def test_real_whisper_cli_integration(tmp_path: Path) -> None:
    """Verify real whisper-cli.exe transcribes a synthesized 16kHz WAV and cleans up."""
    settings = load_settings()
    raw_sapi = tmp_path / "sapi.wav"
    wav_16k = tmp_path / "speech_16k.wav"

    ps_cmd = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"$s.SetOutputToWaveFile('{raw_sapi}'); "
        "$s.Speak('Testing local whisper transcription.'); "
        "$s.Dispose()"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], check=True)
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(raw_sapi), "-ar", "16000", "-ac", "1", "-sample_fmt", "s16", str(wav_16k)],
        check=True,
        capture_output=True,
    )

    engine = WhisperEngine(
        executable=settings.whisper.executable,
        model=settings.whisper.model,
        threads=settings.whisper.threads,
        language=settings.whisper.language,
        timeout_seconds=settings.whisper.timeout_seconds,
        output_dir=tmp_path,
    )
    transcriber = Transcriber(engine)
    result = transcriber.transcribe_file(wav_16k)

    assert "testing" in result.text.lower()
    assert "transcription" in result.text.lower()
    # Ensure temporary .txt files created by -otxt were cleaned up
    assert list(tmp_path.glob("whisper_*.txt")) == []
