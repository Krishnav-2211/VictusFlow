<h1>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/svg/00-readme-header.svg">
  <img src="docs/svg/light/00-readme-header.svg" alt="VictusFlow: local voice typing for Windows">
</picture>
</h1>

<a href="GET_STARTED.md">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/svg/light/get-started-heading.png">
  <img src="docs/svg/light/get-started-heading.png" alt="New to VictusFlow? Start with the visual guide">
</picture>
</a>

**Local voice typing for Windows.** Hold a shortcut in any app, speak, release, and clean text appears at your cursor.
Speech recognition runs on your own PC with [whisper.cpp](https://github.com/ggml-org/whisper.cpp). Your voice is never uploaded.

- Push-to-talk anywhere: hold the hotkey, talk, release.
- Hands-free mode: double-tap the hotkey to keep recording, press once to stop.
- 100% offline speech-to-text (Whisper). No account, no cloud, no telemetry.
- Live audio bars in a small recording pill that react to your voice.
- Optional AI cleanup with a local [Ollama](https://ollama.com) model (punctuation, lists, tidy-up).
- Selected-text transforms: turn highlighted text into a clear prompt, a polished version, or an email (needs Ollama).
- History, stats, scratchpad, dictionary and snippets in a dashboard.
- Three themes: **Victus Carbon**, **Neon Pulse** and **Ember**.

> **Just want the app?** Follow the simple picture-by-picture guide: **[GET_STARTED.md](GET_STARTED.md)**. This page is the technical guide for developers and advanced users.

> VictusFlow uses PieFlow's open-source interface as its starting point. See [Credits](#credits).

---

## Requirements

| What | Details |
| --- | --- |
| Operating system | Windows 10 or 11 (64-bit) |
| Python | 3.10 or newer (developed on 3.13). Install from [python.org](https://www.python.org/downloads/) and tick **Add python.exe to PATH** |
| Node.js | LTS version from [nodejs.org](https://nodejs.org) (needed to run the Electron interface) |
| Microphone | Any input device Windows can see |
| Whisper engine | `whisper-cli.exe` from whisper.cpp (see below). Not included |
| Whisper model | A ggml model file such as `ggml-base.bin` (see below). Not included |
| Microsoft Visual C++ Redistributable | Usually already installed. If `whisper-cli.exe` fails to start, install the [x64 package](https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist) |
| Ollama (optional) | Only for AI cleanup and text transforms. Everything else works without it |

Disk space: about 1 GB for the app and its packages, plus the model (75 MB to 3 GB, see the table below).

---

## Quick start

### Option 1: Installer (easiest)

> Prefer pictures? The **[visual guide (GET_STARTED.md)](GET_STARTED.md)** shows every click.

1. Open the **Releases** page of this repository and download **`VictusFlow-Setup-x.y.z.exe`**.
2. Run it. Windows may show a blue **"Windows protected your PC"** screen because the installer is not code-signed (certificates cost money). Click **More info**, then **Run anyway**.
3. Start **VictusFlow** from the Start menu. Whisper and the `base` model are already included, so it works right away. Click into any text field, **hold `Ctrl + Shift + Space`**, speak, and release.

You do not need Python or Node.js for the installer. Your settings and history are stored in `%APPDATA%\VictusFlow`, and they are kept when you update or uninstall.

Want a bigger or different model? Download it (see the table below) and point to it in **Settings > Voice & Whisper**.

### Option 2: Run from source

1. **Download** the latest release from the Releases page of this repository, or clone it, and unzip it somewhere (for example `C:\VictusFlow`).
2. **Run `setup.bat`** (double-click). It creates a Python environment, installs the Python packages, and installs the app packages.
3. **Get Whisper** (one time, see the next section): the engine and one model.
4. **Run `start.bat`.** On first launch VictusFlow looks for Whisper automatically. If it cannot find it, open **Settings > Voice & Whisper** and use **Browse**.
5. Click into any text field, **hold `Ctrl + Shift + Space`**, speak, and release.

Prefer the terminal?

```bat
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
npm install
npm start
```

---

## Getting Whisper (source version only)

The installer already includes Whisper and the `base` model. When you run from source, VictusFlow does not bundle them and you need two files.

### 1. The engine: `whisper-cli.exe`

1. Open the [whisper.cpp releases](https://github.com/ggml-org/whisper.cpp/releases).
2. Under **Assets** of the latest release, download **`whisper-bin-x64.zip`** (works on any PC). If you have an NVIDIA graphics card, the `whisper-cublas-...-bin-x64.zip` build is faster.
3. Extract it into `engines\whisper\` inside the VictusFlow folder. The result should look like `engines\whisper\Release\whisper-cli.exe` or `engines\whisper\whisper-cli.exe`. Both are found automatically.

### 2. The model: a `ggml-*.bin` file

Download one model from [Hugging Face: ggerganov/whisper.cpp](https://huggingface.co/ggerganov/whisper.cpp/tree/main) and put it in the `models` folder of VictusFlow (create it if needed).

| Model file | Size (approx.) | Speed | Accuracy | Good for |
| --- | --- | --- | --- | --- |
| `ggml-tiny.bin` | 75 MB | fastest | basic | very slow PCs |
| **`ggml-base.bin`** | 142 MB | fast | good | **recommended start** |
| `ggml-small.bin` | 466 MB | medium | better | accents, other languages |
| `ggml-medium.bin` | 1.5 GB | slow on CPU | very good | fast PC or NVIDIA GPU |
| `ggml-large-v3.bin` | 3 GB | slowest | best | strong GPU only |

Tips:

- Files ending in `.en` (for example `ggml-base.en.bin`) are English-only and a little more accurate for English. Use the plain versions for Hindi or other languages.
- Names with `q5_0`, `q5_1` or `q8_0` are compressed versions: smaller files and slightly lower accuracy.

### How VictusFlow finds Whisper

On first launch (and whenever you press **Auto-detect**) it checks, in this order:

1. `engines\whisper\` and `models\` inside the VictusFlow folder
2. `%LOCALAPPDATA%\Filee\engines\whisper\` and `...\whisper-model\`
3. Common folders such as `C:\whisper.cpp`, `C:\whisper`, and `whisper.cpp` in your user folder
4. Any `whisper-cli.exe` on your system `PATH`
5. A `models` folder next to the executable it found

If you keep Whisper somewhere else, open **Settings > Voice & Whisper**, paste the full path (or press **Browse**), and use **Test engine** to confirm it starts. Quotes around a pasted path are fine, and you can paste a folder instead of a file.

---

## Using VictusFlow

| Action | Default shortcut |
| --- | --- |
| Dictate (hold while speaking) | `Ctrl + Shift + Space` |
| Hands-free mode | Double-tap the shortcut. Press it once more to stop |
| Turn selected text into an AI prompt | `Ctrl + Alt + 1` (needs Ollama) |
| Polish selected text | `Ctrl + Alt + 2` (needs Ollama) |
| Rewrite selected text as an email | `Ctrl + Alt + 3` (needs Ollama) |

The recording pill shows **Listening** with live bars, then **Transcribing**, and the text is typed into the app that has focus. The dashboard keeps your history, word counts and a scratchpad where you can try it out.

VictusFlow lives in the system tray. Closing the dashboard window keeps it running; use the tray icon to quit.

### Settings

- **Appearance:** switch between Victus Carbon, Neon Pulse and Ember.
- **Voice & Whisper:** engine and model paths, language, microphone.
- **Selected-Text Transforms** and **LLM Formatting:** Ollama features, off by default.
- **Clipboard & Insertion:** auto-insert and clipboard restore behaviour.

### Optional: AI cleanup with Ollama

1. Install [Ollama](https://ollama.com) and run `ollama pull llama3.2:3b`.
2. In **Settings > LLM Formatting**, turn it on. The formatting mode adds punctuation and structure without rewriting your words. If Ollama is unavailable, VictusFlow falls back to the plain Whisper text.

---

## Privacy

- Audio is recorded on your PC and sent only to the local `whisper-cli.exe`. The temporary recording is deleted after a successful transcription.
- There is no cloud service, account or telemetry. The only network traffic is to Ollama on `localhost`, and only if you enable it.
- Your dictation history is stored in `storage\history.json` on your PC (installer version: in `%APPDATA%\VictusFlow`). You can delete entries or clear everything from the History page.
- Your personal settings are stored in `config\settings.json` (installer version: `%APPDATA%\VictusFlow\config\settings.json`, history in `%APPDATA%\VictusFlow\storage`). This file and your history are listed in `.gitignore` so they are never committed.

---

## Troubleshooting

> Not a developer? The **[visual guide](GET_STARTED.md)** has simpler fixes, written in plain language.

| Problem | What to do |
| --- | --- |
| "Whisper is not set up yet" | Open Settings > Voice & Whisper, press **Auto-detect** or set both paths, then **Test engine** |
| "Could not start whisper-cli.exe" | Install the Microsoft Visual C++ Redistributable (x64), then try again |
| Nothing is typed into an app | If that app runs as administrator, run VictusFlow as administrator too |
| Wrong microphone | Pick the right one in Settings > Voice & Whisper |
| Transcription is slow | Use a smaller model (`ggml-base.bin`) or an NVIDIA build of whisper.cpp |
| Shortcut does nothing | Another program may use the same shortcut. Change it in `config\settings.json` (`hotkey.default`) and restart |
| App does not start after install | Run `setup.bat` again and read the messages. Check that `node --version` and `py -3 --version` work in a terminal |

A recording that could not be transcribed is kept in the `storage\temp` folder (installer version: inside `%APPDATA%\VictusFlow`) so you do not lose it. Transcripts that could not be typed are saved there as `recovered_transcript_*.txt`.

---

## Project layout

```
backend_bridge.py      Python backend used by the Electron app (JSON lines over stdin/stdout)
main.py                Console-only version (no interface)
core/                  Audio recording, hotkeys, text insertion, config, Whisper locator
engines/               Whisper (whisper-cli) and Ollama wrappers
electron/              Electron main process, preload bridge, tray
renderer/              Dashboard and recording overlay (HTML, CSS, JS)
config/                settings.default.json (template). settings.json is created on first run
tests/                 Automated tests
assets/                Tray icons and the app icon
.github/workflows/     Builds the Windows installer when a release is published
```

## Development

```bat
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
npm test
```

### Building the installer

The installer is built automatically on GitHub when a release is published (see `.github/workflows/release.yml`). It packages the Python backend with PyInstaller, downloads whisper.cpp and the `base` model, and wraps everything with electron-builder. You can also start the build by hand from the **Actions** tab.

Most tests run anywhere. A few integration tests need Windows, Whisper, ffmpeg or Ollama and are skipped automatically when those are missing.

---

## Code signing policy

The Windows installer is currently **not code-signed**, so Windows SmartScreen and some browsers warn about new downloads until the file builds a reputation. VictusFlow is applying to the free [SignPath Foundation](https://signpath.org) open-source code signing program. Until it is approved, installers are unsigned.

When signing is active, it applies only to installers built from this repository by GitHub Actions, and this section will carry the required notice: *"Free code signing provided by SignPath.io, certificate by SignPath Foundation."*

- **Roles:** author, reviewer and approver: [Krishnav-2211](https://github.com/Krishnav-2211) (single maintainer).
- **Privacy:** VictusFlow does not send your data to other systems. Speech recognition runs on your PC, and the optional Ollama connection stays on `localhost`.

## Credits

- **PieFlow** by Shivank Goura (MIT License): VictusFlow's dashboard and overlay are built on PieFlow's open-source interface. See `THIRD_PARTY_NOTICES.md`.
- **whisper.cpp** and **OpenAI Whisper** (MIT License): the speech recognition engine and models.
- **Electron** (MIT License) for the desktop shell.
- **Satoshi** font by Indian Type Foundry, used under its free font license (see `THIRD_PARTY_NOTICES.md`).
- Optional AI cleanup runs through **Ollama**.

## License

See `LICENSE` for VictusFlow's own license and `THIRD_PARTY_NOTICES.md` for the licenses of the parts built on other projects.
