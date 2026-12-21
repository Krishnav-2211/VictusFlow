"""Find and validate the Whisper CLI executable and ggml model for VictusFlow.

VictusFlow does not bundle Whisper. It talks to ``whisper-cli.exe`` from
whisper.cpp and a ggml model file (for example ``ggml-base.bin``). This module:

* searches the usual places for both files (first run and the Auto-detect button),
* checks a path the user pasted (including folders and quoted paths),
* can start ``whisper-cli.exe -h`` to prove the executable actually runs.

It only uses the standard library so it is easy to test.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

# Where to look: one folder, or several (your data folder first, then the app's bundled files).
Roots = Path | Sequence[Path]

EXE_NAMES = ("whisper-cli.exe", "whisper-cli")

# Best first. Anything else that matches ggml-*.bin is ranked after these.
MODEL_PREFERENCE = (
    "ggml-base.bin",
    "ggml-base.en.bin",
    "ggml-small.bin",
    "ggml-small.en.bin",
    "ggml-medium.bin",
    "ggml-medium.en.bin",
    "ggml-large-v3-turbo.bin",
    "ggml-tiny.bin",
    "ggml-tiny.en.bin",
    "ggml-large-v3.bin",
)

MIN_MODEL_BYTES = 10 * 1024 * 1024  # the smallest real model (tiny) is ~75 MB
GGML_MAGIC = b"lmgg"  # "ggml" magic number, little-endian


@dataclass(frozen=True)
class PathCheck:
    """Result of checking one path."""

    path: str
    ok: bool
    message: str
    warning: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# --------------------------------------------------------------------------- #
# Path helpers
# --------------------------------------------------------------------------- #


def clean_user_path(raw: object) -> str:
    """Strip quotes/whitespace and expand ``%VARS%`` and ``~`` in a pasted path."""
    text = str(raw or "").strip().strip('"').strip("'").strip()
    if not text:
        return ""
    return os.path.expandvars(os.path.expanduser(text))


def _as_roots(roots: Roots) -> list[Path]:
    if isinstance(roots, Path):
        return [roots]
    return [Path(r) for r in roots]


def resolve_setting_path(value: object, project_root: Roots) -> Path | None:
    """Turn a settings value into an absolute path (relative = inside the first root)."""
    text = clean_user_path(value)
    if not text:
        return None
    path = Path(text)
    return path if path.is_absolute() else (_as_roots(project_root)[0] / path)


def _unique(paths: list[Path]) -> list[Path]:
    seen: set[str] = set()
    result: list[Path] = []
    for path in paths:
        key = os.path.normcase(str(path))
        if key not in seen:
            seen.add(key)
            result.append(path)
    return result


def _with_subfolders(bases: list[Path]) -> list[Path]:
    """whisper.cpp release zips put the exe in ``Release``; source builds in build/bin/Release."""
    expanded: list[Path] = []
    for base in bases:
        expanded.extend(
            [base, base / "Release", base / "bin", base / "build" / "bin" / "Release", base / "build" / "bin"]
        )
    return _unique(expanded)


def executable_search_dirs(project_root: Roots) -> list[Path]:
    bases: list[Path] = []
    for root in _as_roots(project_root):
        bases += [root / "engines" / "whisper", root / "whisper", root / "bin"]
    local = os.environ.get("LOCALAPPDATA")
    if local:
        bases += [
            Path(local) / "Filee" / "engines" / "whisper",
            Path(local) / "Programs" / "whisper.cpp",
            Path(local) / "whisper.cpp",
        ]
    home = Path.home()
    bases += [home / "whisper.cpp", home / "whisper", home / "tools" / "whisper"]
    bases += [Path("C:/whisper.cpp"), Path("C:/whisper"), Path("C:/tools/whisper")]
    return _with_subfolders(bases)


def model_search_dirs(project_root: Roots, executable: Path | None = None) -> list[Path]:
    dirs: list[Path] = []
    for root in _as_roots(project_root):
        dirs += [root / "models", root / "engines" / "whisper-model", root / "engines" / "models"]
    local = os.environ.get("LOCALAPPDATA")
    if local:
        dirs += [
            Path(local) / "Filee" / "engines" / "whisper-model",
            Path(local) / "whisper.cpp" / "models",
        ]
    if executable is not None:
        dirs += [executable.parent / "models", executable.parent.parent / "models"]
    home = Path.home()
    dirs += [home / "whisper.cpp" / "models", home / "whisper-models", home / "whisper" / "models"]
    dirs += [Path("C:/whisper.cpp/models"), Path("C:/whisper/models")]
    return _unique(dirs)


# --------------------------------------------------------------------------- #
# Searching
# --------------------------------------------------------------------------- #


def find_whisper_executable(project_root: Roots) -> Path | None:
    """Return the first whisper-cli executable found, or None."""
    for directory in executable_search_dirs(project_root):
        for name in EXE_NAMES:
            candidate = directory / name
            if candidate.is_file():
                return candidate
    on_path = shutil.which("whisper-cli")
    return Path(on_path) if on_path else None


def _model_rank(path: Path) -> tuple[int, str]:
    name = path.name.lower()
    try:
        return (MODEL_PREFERENCE.index(name), name)
    except ValueError:
        return (len(MODEL_PREFERENCE), name)


def _is_model_file(path: Path) -> bool:
    name = path.name.lower()
    return (
        path.is_file()
        and name.startswith("ggml-")
        and name.endswith(".bin")
        and "encoder" not in name
        and "for-tests" not in name
    )


def best_model_in(directory: Path) -> Path | None:
    """Best ggml model inside one folder (base preferred), or None."""
    try:
        models = [p for p in directory.iterdir() if _is_model_file(p)]
    except OSError:
        return None
    return min(models, key=_model_rank) if models else None


def find_whisper_model(project_root: Roots, executable: Path | None = None) -> Path | None:
    """Return the best ggml model found in the usual folders, or None."""
    candidates: list[Path] = []
    for directory in model_search_dirs(project_root, executable):
        best = best_model_in(directory)
        if best is not None:
            candidates.append(best)
    return min(candidates, key=_model_rank) if candidates else None


# --------------------------------------------------------------------------- #
# Checking what the user typed or pasted
# --------------------------------------------------------------------------- #


def check_executable(value: object) -> PathCheck:
    text = clean_user_path(value)
    if not text:
        return PathCheck("", False, "Not set. Use Auto-detect or Browse.")
    path = Path(text)
    if path.is_dir():
        for name in EXE_NAMES:
            if (path / name).is_file():
                return check_executable(str(path / name))
        return PathCheck(text, False, "That is a folder and whisper-cli.exe is not inside it.")
    if not path.is_file():
        return PathCheck(text, False, "File not found.")
    if path.suffix.lower() not in (".exe", ""):
        return PathCheck(text, False, "Expected whisper-cli.exe.")
    return PathCheck(str(path), True, "Found.")


def check_model(value: object) -> PathCheck:
    text = clean_user_path(value)
    if not text:
        return PathCheck("", False, "Not set. Use Auto-detect or Browse.")
    path = Path(text)
    if path.is_dir():
        best = best_model_in(path)
        if best is None:
            return PathCheck(text, False, "No ggml-*.bin model found in that folder.")
        return check_model(str(best))
    if not path.is_file():
        return PathCheck(text, False, "File not found.")
    if path.suffix.lower() != ".bin":
        return PathCheck(str(path), False, "Expected a ggml model file ending in .bin (for example ggml-base.bin).")
    try:
        size = path.stat().st_size
        with path.open("rb") as handle:
            magic = handle.read(4)
    except OSError as exc:
        return PathCheck(str(path), False, f"Could not read the file: {exc}")
    if size < MIN_MODEL_BYTES:
        return PathCheck(str(path), False, "File is too small to be a Whisper model.")
    size_mb = size / (1024 * 1024)
    if magic != GGML_MAGIC:
        return PathCheck(
            str(path),
            True,
            f"Found ({size_mb:.0f} MB), but it does not look like a ggml Whisper model. Transcription may fail.",
            warning=True,
        )
    return PathCheck(str(path), True, f"Found ({size_mb:.0f} MB).")


def run_executable_check(value: object, timeout: float = 10.0) -> PathCheck:
    """Check the path, then really start ``whisper-cli -h`` to prove it runs."""
    checked = check_executable(value)
    if not checked.ok:
        return checked
    try:
        completed = subprocess.run(
            [checked.path, "-h"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            shell=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired:
        return PathCheck(checked.path, False, "whisper-cli.exe did not respond in time.")
    except OSError as exc:
        return PathCheck(
            checked.path,
            False,
            f"Could not start whisper-cli.exe: {exc}. A missing Microsoft Visual C++ Redistributable is a common cause.",
        )
    output = ((completed.stdout or "") + (completed.stderr or "")).lower()
    if completed.returncode == 0 or "usage" in output:
        return PathCheck(checked.path, True, "whisper-cli.exe starts correctly.")
    return PathCheck(checked.path, False, f"whisper-cli.exe exited with code {completed.returncode}.")


def whisper_status(whisper_cfg: dict[str, Any], project_root: Roots) -> dict[str, Any]:
    """Status of both paths as plain data for the UI."""
    exe_path = resolve_setting_path(whisper_cfg.get("executable"), project_root)
    model_path = resolve_setting_path(whisper_cfg.get("model"), project_root)
    exe = check_executable(exe_path if exe_path else "")
    model = check_model(model_path if model_path else "")
    return {
        "executable": exe.to_dict(),
        "model": model.to_dict(),
        "ready": exe.ok and model.ok,
    }


# --------------------------------------------------------------------------- #
# Writing detected paths into settings.json
# --------------------------------------------------------------------------- #


def autodetect_into_config(config_path: Path, project_root: Roots, force: bool = False) -> dict[str, bool]:
    """Fill ``whisper.executable`` / ``whisper.model`` in settings.json.

    By default only a missing or invalid path is replaced. With ``force=True`` a
    path is replaced whenever something was found (used by the Auto-detect button).
    Returns which of the two values were changed.
    """
    raw = json.loads(Path(config_path).read_text(encoding="utf-8"))
    whisper = raw.setdefault("whisper", {})
    changed = {"executable": False, "model": False}

    current_exe = check_executable(resolve_setting_path(whisper.get("executable"), project_root) or "")
    if force or not current_exe.ok:
        found_exe = find_whisper_executable(project_root)
        if found_exe is not None:
            whisper["executable"] = str(found_exe)
            changed["executable"] = str(found_exe) != current_exe.path

    exe_for_model = resolve_setting_path(whisper.get("executable"), project_root)
    current_model = check_model(resolve_setting_path(whisper.get("model"), project_root) or "")
    if force or not current_model.ok:
        found_model = find_whisper_model(project_root, exe_for_model)
        if found_model is not None:
            whisper["model"] = str(found_model)
            changed["model"] = str(found_model) != current_model.path

    if any(changed.values()):
        Path(config_path).write_text(json.dumps(raw, indent=2, ensure_ascii=False), encoding="utf-8")
    return changed
