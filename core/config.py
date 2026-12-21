"""Configuration loading and validation for VictusFlow."""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core.whisper_locator import check_executable, check_model, resolve_setting_path


class ConfigError(Exception):
    """Raised when configuration is missing or invalid."""


@dataclass(frozen=True)
class AppSettings:
    name: str
    version: str


@dataclass(frozen=True)
class HotkeySettings:
    default: str
    double_tap_lock: bool = True


@dataclass(frozen=True)
class AudioSettings:
    sample_rate: int
    channels: int
    sample_width: int
    device: int | str | None
    min_duration_seconds: float


@dataclass(frozen=True)
class WhisperSettings:
    executable: Path
    model: Path
    threads: int
    language: str
    timeout_seconds: int


@dataclass(frozen=True)
class TranscriptionSettings:
    auto_insert: bool
    restore_clipboard: bool
    preserve_audio_on_error: bool
    delete_audio_after_success: bool


@dataclass(frozen=True)
class LlmSettings:
    enabled: bool
    provider: str
    base_url: str
    model: str
    mode: str
    timeout_seconds: int


@dataclass(frozen=True)
class TransformSettings:
    enabled: bool
    prompt_hotkey: str
    polish_hotkey: str
    email_hotkey: str


@dataclass(frozen=True)
class Settings:
    application: AppSettings
    theme: str
    hotkey: HotkeySettings
    audio: AudioSettings
    whisper: WhisperSettings
    transcription: TranscriptionSettings
    llm: LlmSettings
    transforms: TransformSettings
    temp_dir: Path


def _require_dict(data: dict[str, Any], key: str) -> dict[str, Any]:
    val = data.get(key)
    if not isinstance(val, dict):
        raise ConfigError(f"Missing or invalid '{key}' section in settings.json.")
    return val


def ensure_user_config(cfg_path: Path, default_path: Path | None = None) -> None:
    """Create ``settings.json`` from ``settings.default.json`` on first run.

    ``settings.json`` is personal (paths, theme) and is not stored in git. In the
    installed app it lives in the user's AppData folder while the default template
    is bundled with the app, so the template location can be passed in.
    """
    if cfg_path.is_file():
        return
    default_path = default_path or cfg_path.with_name("settings.default.json")
    if default_path.is_file():
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(default_path, cfg_path)


def load_settings(config_path: Path | None = None, base_dir: Path | None = None) -> Settings:
    """Load and validate application settings from JSON."""
    project_root = base_dir or Path(__file__).resolve().parent.parent
    cfg_path = config_path or (project_root / "config" / "settings.json")

    ensure_user_config(cfg_path)
    if not cfg_path.is_file():
        raise ConfigError(f"Configuration file not found: {cfg_path}")

    try:
        raw = json.loads(cfg_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"Invalid JSON in configuration file {cfg_path}: {exc}") from exc

    if not isinstance(raw, dict):
        raise ConfigError("Configuration root must be a JSON object.")

    app_raw = _require_dict(raw, "application")
    hotkey_raw = _require_dict(raw, "hotkey")
    audio_raw = _require_dict(raw, "audio")
    whisper_raw = _require_dict(raw, "whisper")
    trans_raw = _require_dict(raw, "transcription")
    llm_raw = raw.get("llm", {})
    if not isinstance(llm_raw, dict):
        raise ConfigError("Invalid 'llm' section in settings.json.")
    transforms_raw = raw.get("transforms", {})
    if not isinstance(transforms_raw, dict):
        raise ConfigError("Invalid 'transforms' section in settings.json.")
    storage_raw = raw.get("storage", {})
    if not isinstance(storage_raw, dict):
        raise ConfigError("Invalid 'storage' section in settings.json.")

    temp_dir_raw = storage_raw.get("temp_dir", "storage/temp")
    temp_dir = Path(temp_dir_raw)
    if not temp_dir.is_absolute():
        temp_dir = (project_root / temp_dir).resolve()

    # Empty means "not set up yet" (Path("") has no name). Relative paths are
    # resolved against the project folder.
    executable = resolve_setting_path(whisper_raw.get("executable"), project_root) or Path("")
    model = resolve_setting_path(whisper_raw.get("model"), project_root) or Path("")

    settings = Settings(
        application=AppSettings(
            name=str(app_raw.get("name", "VictusFlow")),
            version=str(app_raw.get("version", "0.5.1")),
        ),
        theme=str(raw.get("theme", "ember")).strip().lower() or "ember",
        hotkey=HotkeySettings(
            default=str(hotkey_raw.get("default", "ctrl+shift+space")).strip().lower(),
            double_tap_lock=bool(hotkey_raw.get("double_tap_lock", True)),
        ),
        audio=AudioSettings(
            sample_rate=int(audio_raw.get("sample_rate", 16000)),
            channels=int(audio_raw.get("channels", 1)),
            sample_width=int(audio_raw.get("sample_width", 2)),
            device=audio_raw.get("device"),
            min_duration_seconds=float(audio_raw.get("min_duration_seconds", 0.25)),
        ),
        whisper=WhisperSettings(
            executable=executable,
            model=model,
            threads=int(whisper_raw.get("threads", 8)),
            language=str(whisper_raw.get("language", "auto")),
            timeout_seconds=int(whisper_raw.get("timeout_seconds", 180)),
        ),
        transcription=TranscriptionSettings(
            auto_insert=bool(trans_raw.get("auto_insert", True)),
            restore_clipboard=bool(trans_raw.get("restore_clipboard", True)),
            preserve_audio_on_error=bool(trans_raw.get("preserve_audio_on_error", True)),
            delete_audio_after_success=bool(trans_raw.get("delete_audio_after_success", True)),
        ),
        llm=LlmSettings(
            enabled=bool(llm_raw.get("enabled", False)),
            provider=str(llm_raw.get("provider", "ollama")),
            base_url=str(llm_raw.get("base_url", "http://localhost:11434")),
            model=str(llm_raw.get("model", "llama3.2:3b")),
            mode=str(llm_raw.get("mode", "format")),
            timeout_seconds=int(llm_raw.get("timeout_seconds", 15)),
        ),
        transforms=TransformSettings(
            enabled=bool(transforms_raw.get("enabled", True)),
            prompt_hotkey=str(transforms_raw.get("prompt_hotkey", "win+alt+1")).strip().lower(),
            polish_hotkey=str(transforms_raw.get("polish_hotkey", "win+alt+2")).strip().lower(),
            email_hotkey=str(transforms_raw.get("email_hotkey", "win+alt+3")).strip().lower(),
        ),
        temp_dir=temp_dir,
    )

    validate_settings(settings)
    return settings


def whisper_problem(settings: Settings) -> str | None:
    """Explain why Whisper cannot be used yet, or return None when it is ready.

    Missing Whisper paths are not a config error: the app still starts so the
    user can fix them in Settings.
    """
    executable = settings.whisper.executable
    model = settings.whisper.model
    exe_check = check_executable(executable if executable.name else "")
    if not exe_check.ok:
        return f"Whisper engine (whisper-cli.exe): {exe_check.message}"
    model_check = check_model(model if model.name else "")
    if not model_check.ok:
        return f"Whisper model (ggml .bin): {model_check.message}"
    return None


def validate_settings(settings: Settings) -> None:
    """Validate numeric bounds. Whisper paths are checked separately by whisper_problem()."""
    if settings.whisper.threads < 1:
        raise ConfigError("whisper.threads must be >= 1.")
    if settings.whisper.timeout_seconds < 1:
        raise ConfigError("whisper.timeout_seconds must be >= 1.")
    if settings.audio.sample_rate < 8000:
        raise ConfigError("audio.sample_rate must be >= 8000.")
    if settings.audio.channels not in (1, 2):
        raise ConfigError("audio.channels must be 1 or 2.")
    if settings.audio.sample_width != 2:
        raise ConfigError("audio.sample_width must be 2 (16-bit PCM).")
    if settings.llm.timeout_seconds < 1:
        raise ConfigError("llm.timeout_seconds must be >= 1.")
