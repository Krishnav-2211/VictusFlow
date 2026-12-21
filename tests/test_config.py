"""Tests for settings loading: first run and missing Whisper must not crash."""

import json
from pathlib import Path

import pytest

from core.config import ConfigError, ensure_user_config, load_settings, whisper_problem


def write_default(config_dir: Path, **whisper: str) -> None:
    config_dir.mkdir(parents=True, exist_ok=True)
    data = json.loads((Path(__file__).resolve().parent.parent / "config" / "settings.default.json").read_text("utf-8"))
    data["whisper"].update(whisper)
    (config_dir / "settings.default.json").write_text(json.dumps(data), encoding="utf-8")


def test_first_run_creates_settings_from_default(tmp_path: Path) -> None:
    write_default(tmp_path / "config")
    settings = load_settings(base_dir=tmp_path)
    assert (tmp_path / "config" / "settings.json").is_file()
    assert settings.theme == "ember"


def test_missing_whisper_paths_do_not_crash_and_are_reported(tmp_path: Path) -> None:
    write_default(tmp_path / "config")
    settings = load_settings(base_dir=tmp_path)
    problem = whisper_problem(settings)
    assert problem is not None and "whisper-cli" in problem


def test_wrong_whisper_path_is_reported_not_raised(tmp_path: Path) -> None:
    write_default(tmp_path / "config", executable=str(tmp_path / "nope.exe"), model=str(tmp_path / "nope.bin"))
    assert whisper_problem(load_settings(base_dir=tmp_path)) is not None


def test_valid_whisper_paths_report_no_problem(tmp_path: Path) -> None:
    exe = tmp_path / "engines" / "whisper" / "whisper-cli.exe"
    model = tmp_path / "models" / "ggml-base.bin"
    exe.parent.mkdir(parents=True)
    model.parent.mkdir(parents=True)
    exe.write_bytes(b"MZ")
    model.write_bytes(b"lmgg" + b"\0" * (11 * 1024 * 1024))
    write_default(tmp_path / "config", executable="engines/whisper/whisper-cli.exe", model="models/ggml-base.bin")
    assert whisper_problem(load_settings(base_dir=tmp_path)) is None


def test_bad_numbers_still_raise(tmp_path: Path) -> None:
    write_default(tmp_path / "config")
    cfg = tmp_path / "config" / "settings.json"
    ensure_user_config(cfg)
    data = json.loads(cfg.read_text("utf-8"))
    data["whisper"]["threads"] = 0
    cfg.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ConfigError):
        load_settings(base_dir=tmp_path)


def test_first_run_can_copy_default_from_another_folder(tmp_path: Path) -> None:
    bundled = tmp_path / "resources" / "config"
    write_default(bundled)
    user_cfg = tmp_path / "appdata" / "config" / "settings.json"
    ensure_user_config(user_cfg, bundled / "settings.default.json")
    assert user_cfg.is_file()
