"""Tests for finding and checking the Whisper executable and model."""

import json
from pathlib import Path

import pytest

from core import whisper_locator as wl


def make_model(path: Path, size: int = wl.MIN_MODEL_BYTES + 1, magic: bytes = wl.GGML_MAGIC) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(magic + b"\0" * (size - len(magic)))
    return path


def make_exe(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"MZ")
    return path


@pytest.fixture(autouse=True)
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Keep searches inside tmp_path so the real PC never affects the tests."""
    local = tmp_path / "LocalAppData"
    local.mkdir()
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path / "home"))
    monkeypatch.setattr(wl.shutil, "which", lambda name: None)
    return local


def test_clean_user_path_strips_quotes_and_expands_vars(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MYDIR", "/opt/whisper")
    assert wl.clean_user_path('  "C:\\tools\\whisper-cli.exe"  ') == "C:\\tools\\whisper-cli.exe"
    assert wl.clean_user_path("$MYDIR/x.bin") == "/opt/whisper/x.bin"
    assert wl.clean_user_path(None) == ""


def test_finds_executable_in_filee_default_location(isolated_env: Path, tmp_path: Path) -> None:
    exe = make_exe(isolated_env / "Filee" / "engines" / "whisper" / "whisper-cli.exe")
    assert wl.find_whisper_executable(tmp_path / "project") == exe


def test_finds_executable_in_release_subfolder(tmp_path: Path) -> None:
    project = tmp_path / "project"
    exe = make_exe(project / "engines" / "whisper" / "Release" / "whisper-cli.exe")
    assert wl.find_whisper_executable(project) == exe


def test_project_folder_wins_over_other_locations(isolated_env: Path, tmp_path: Path) -> None:
    project = tmp_path / "project"
    local_exe = make_exe(project / "engines" / "whisper" / "whisper-cli.exe")
    make_exe(isolated_env / "Filee" / "engines" / "whisper" / "whisper-cli.exe")
    assert wl.find_whisper_executable(project) == local_exe


def test_executable_not_found_returns_none(tmp_path: Path) -> None:
    assert wl.find_whisper_executable(tmp_path / "project") is None


def test_model_prefers_base_over_other_sizes(tmp_path: Path) -> None:
    folder = tmp_path / "project" / "models"
    make_model(folder / "ggml-small.bin")
    base = make_model(folder / "ggml-base.bin")
    make_model(folder / "ggml-tiny.bin")
    assert wl.find_whisper_model(tmp_path / "project") == base


def test_model_search_ignores_encoder_files(tmp_path: Path) -> None:
    folder = tmp_path / "project" / "models"
    make_model(folder / "ggml-base-encoder-openvino.bin")
    assert wl.find_whisper_model(tmp_path / "project") is None


def test_model_found_next_to_executable(tmp_path: Path) -> None:
    exe = make_exe(tmp_path / "tools" / "whisper" / "Release" / "whisper-cli.exe")
    model = make_model(exe.parent / "models" / "ggml-base.en.bin")
    assert wl.find_whisper_model(tmp_path / "project", exe) == model


def test_check_executable_variants(tmp_path: Path) -> None:
    exe = make_exe(tmp_path / "bin" / "whisper-cli.exe")
    assert wl.check_executable("").ok is False
    assert wl.check_executable(tmp_path / "nope.exe").ok is False
    assert wl.check_executable(f'"{exe}"').ok is True  # quoted paste
    folder_check = wl.check_executable(exe.parent)  # folder resolves to the file inside
    assert folder_check.ok and folder_check.path == str(exe)
    notexe = tmp_path / "bin" / "notes.txt"
    notexe.write_text("x")
    assert wl.check_executable(notexe).ok is False


def test_check_model_variants(tmp_path: Path) -> None:
    good = make_model(tmp_path / "ggml-base.bin")
    assert wl.check_model(good).ok and not wl.check_model(good).warning
    assert wl.check_model(good.parent).path == str(good)  # folder resolves to best model

    tiny = make_model(tmp_path / "small" / "ggml-x.bin", size=1024)
    assert wl.check_model(tiny).ok is False

    wrong_ext = tmp_path / "model.txt"
    wrong_ext.write_text("x")
    assert wl.check_model(wrong_ext).ok is False

    odd = make_model(tmp_path / "odd" / "weird.bin", magic=b"nope")
    odd_check = wl.check_model(odd)
    assert odd_check.ok is True and odd_check.warning is True

    assert wl.check_model(tmp_path / "missing.bin").ok is False


def test_whisper_status_reports_ready(tmp_path: Path) -> None:
    project = tmp_path / "project"
    exe = make_exe(project / "engines" / "whisper" / "whisper-cli.exe")
    model = make_model(project / "models" / "ggml-base.bin")
    status = wl.whisper_status({"executable": str(exe), "model": str(model)}, project)
    assert status["ready"] is True

    relative = wl.whisper_status(
        {"executable": "engines/whisper/whisper-cli.exe", "model": "models/ggml-base.bin"}, project
    )
    assert relative["ready"] is True  # relative paths resolve inside the project

    assert wl.whisper_status({}, project)["ready"] is False


def write_config(path: Path, executable: str = "", model: str = "") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"whisper": {"executable": executable, "model": model, "threads": 8}}), encoding="utf-8")


def test_autodetect_fills_empty_config(isolated_env: Path, tmp_path: Path) -> None:
    project = tmp_path / "project"
    exe = make_exe(isolated_env / "Filee" / "engines" / "whisper" / "whisper-cli.exe")
    model = make_model(isolated_env / "Filee" / "engines" / "whisper-model" / "ggml-base.bin")
    cfg = project / "config" / "settings.json"
    write_config(cfg)

    changed = wl.autodetect_into_config(cfg, project)

    saved = json.loads(cfg.read_text(encoding="utf-8"))["whisper"]
    assert changed == {"executable": True, "model": True}
    assert saved["executable"] == str(exe) and saved["model"] == str(model)
    assert saved["threads"] == 8  # other settings untouched


def test_autodetect_keeps_valid_paths_unless_forced(tmp_path: Path) -> None:
    project = tmp_path / "project"
    mine_exe = make_exe(tmp_path / "mine" / "whisper-cli.exe")
    mine_model = make_model(tmp_path / "mine" / "ggml-small.bin")
    found_exe = make_exe(project / "engines" / "whisper" / "whisper-cli.exe")
    found_model = make_model(project / "models" / "ggml-base.bin")
    cfg = project / "config" / "settings.json"
    write_config(cfg, str(mine_exe), str(mine_model))

    assert wl.autodetect_into_config(cfg, project) == {"executable": False, "model": False}
    assert json.loads(cfg.read_text(encoding="utf-8"))["whisper"]["executable"] == str(mine_exe)

    wl.autodetect_into_config(cfg, project, force=True)
    saved = json.loads(cfg.read_text(encoding="utf-8"))["whisper"]
    assert saved["executable"] == str(found_exe) and saved["model"] == str(found_model)


def test_autodetect_nothing_found_changes_nothing(tmp_path: Path) -> None:
    project = tmp_path / "project"
    cfg = project / "config" / "settings.json"
    write_config(cfg)
    assert wl.autodetect_into_config(cfg, project, force=True) == {"executable": False, "model": False}


def test_search_uses_several_roots_data_folder_first(tmp_path: Path) -> None:
    data, app = tmp_path / "data", tmp_path / "app"
    bundled_exe = make_exe(app / "engines" / "whisper" / "whisper-cli.exe")
    bundled_model = make_model(app / "models" / "ggml-base.bin")
    # Only the bundled copy exists: it is found through the second root.
    assert wl.find_whisper_executable([data, app]) == bundled_exe
    assert wl.find_whisper_model([data, app]) == bundled_model
    # A copy the user adds to the data folder wins over the bundled one.
    own_exe = make_exe(data / "engines" / "whisper" / "whisper-cli.exe")
    assert wl.find_whisper_executable([data, app]) == own_exe
