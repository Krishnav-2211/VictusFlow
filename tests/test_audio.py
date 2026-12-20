"""Tests for audio processing and WAV utilities."""

from pathlib import Path

import numpy as np
import pytest

from core.audio import AudioError, resample_audio, save_wav, to_mono, validate_wav
from core.recorder import list_input_devices


def test_to_mono_from_stereo() -> None:
    stereo = np.array([[1000, -1000], [2000, 4000]], dtype=np.int16)
    mono = to_mono(stereo)
    assert mono.ndim == 1
    assert mono.dtype == np.int16
    assert list(mono) == [0, 3000]


def test_resample_audio_48k_to_16k() -> None:
    src_rate = 48000
    dst_rate = 16000
    t = np.linspace(0, 1.0, src_rate, endpoint=False)
    sine = (np.sin(2 * np.pi * 440 * t) * 10000).astype(np.int16)

    resampled = resample_audio(sine, src_rate, dst_rate)
    assert resampled.dtype == np.int16
    assert resampled.shape == (dst_rate,)


def test_save_and_validate_wav(tmp_path: Path) -> None:
    wav_path = tmp_path / "sample.wav"
    samples = np.zeros(16000, dtype=np.int16)
    save_wav(samples, wav_path, sample_rate=16000, channels=1, sample_width=2)

    duration = validate_wav(wav_path, expected_rate=16000, expected_channels=1, expected_width=2)
    assert duration == pytest.approx(1.0, abs=1e-4)

    with pytest.raises(AudioError):
        validate_wav(wav_path, expected_rate=44100)


def test_save_wav_rejects_empty_buffer(tmp_path: Path) -> None:
    with pytest.raises(AudioError):
        save_wav(np.empty(0, dtype=np.int16), tmp_path / "empty.wav")


def test_list_input_devices_returns_at_least_one() -> None:
    devices = list_input_devices()
    assert len(devices) >= 1
    assert all("name" in d and "index" in d for d in devices)
