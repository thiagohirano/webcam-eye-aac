# AGENTS.md — Guide for AI Agents & Contributors

This repository is **Olhar AAC** (`https://github.com/thiagohirano/webcam-eye-aac`), a 100% offline, cross-platform (Linux, macOS, Windows) webcam eye-gaze Augmentative and Alternative Communication (AAC) desktop app built with Python, MediaPipe, ONNX Runtime / Piper TTS, and Qt6/QML (`PySide6-Essentials`).

---

## Architecture Map

| Path | Responsibility |
| --- | --- |
| `app/main.py` | Qt6/QML entrypoint and `--check [--json]` non-GUI environment/QML diagnostics |
| `app/controller.py` | `AppController` QObject bridging eye tracking, TTS, AAC logic, i18n, downloads, onboarding, and QML |
| `app/eye_tracker.py` | MediaPipe Face Landmarker thread, 3D head-pose compensation, One-Euro filter, leaky-integrator dwell, natural blink pause, full & 3s quick-center calibration, positioning coach |
| `app/aac_logic.py` | `AlphabeticalHalvesKeyboard` (multi-language binary-split A–Z + word prediction) and `PhrasesStore` (presets, add/edit/delete, JSON export/import) |
| `app/i18n.py` | `LocaleManager` auto-discovering `app/locales/*.json` and optional user `locales/*.json` (default: `en_US`) |
| `app/locales/*.json` | Complete locale packs (`en_US`, `pt_BR`, `es_ES`, ...) with UI strings, alphabets, word dictionaries, presets, missions, and voice metadata |
| `app/tts_engine.py` | Multi-language offline TTS (Piper ONNX for any language, Canora ONNX for `pt_BR`, OS native TTS fallback), speech speed control, disk WAV cache, emergency alert chime |
| `app/download_models.py` | Model & voice catalog + CLI / in-app downloader with progress callback, cancellation, pinned revision, and SHA-256 verification |
| `app/platform_utils.py` | **All OS-specific logic** (camera discovery/backends, audio playback/recording, OS TTS fallback, emergency alert unmute/volume, battery status, sleep inhibition) |
| `app/qml/Main.qml` | Complete Qt Quick UI with reactive `ctrl.ui` translations, onboarding modal, caregiver panel, phrase manager, history modal, calibration & positioning overlays |
| `tests/` | Automated unit tests + locale schema/parity guardrails + headless QML validation |

---

## Verification Commands

Always run these after making changes:

```bash
# 1. Full test suite (includes locale schema/parity + headless Main.qml warning check)
.venv/bin/python -m unittest discover -s tests -v
# (or: .venv/bin/pytest -v)

# 2. Fast environment & QML syntax diagnostic (machine-readable with --json)
.venv/bin/python -m app.main --check
.venv/bin/python -m app.main --check --json
```

---

## Assisted Installation Playbook (for AI Agents helping non-technical users)

Use this deterministic playbook when a caregiver, clinician, or family member asks you to install Olhar AAC on their machine. Keep explanations short, avoid jargon, and run every command yourself whenever you have shell access.

### Step 0: Confirm target language (1 question max)
If the user did not specify a language, default to `en_US` (or match the language they wrote in: `pt_BR` for Portuguese, `es_ES` for Spanish). Supported built-in codes:
- `en_US` — English (default; downloads MediaPipe Face Landmarker + Piper `en_US-lessac-medium`)
- `pt_BR` — Português (BR) (downloads MediaPipe Face Landmarker + Canora `beatriz` & `rafael`)
- `es_ES` — Español (downloads MediaPipe Face Landmarker + Piper `es_ES-davefx-medium`)

### Step 1: Detect OS and verify Python 3.10–3.12
MediaPipe and PySide6 require **Python 3.10, 3.11, or 3.12** (Python 3.13+ may lack prebuilt wheels).

- **macOS / Linux:**
  ```bash
  for cand in python3.12 python3.11 python3.10 python3; do
    if command -v "$cand" >/dev/null 2>&1; then
      "$cand" -c 'import sys; print(sys.executable, sys.version.split()[0], (3,10) <= sys.version_info[:2] <= (3,12))'
    fi
  done
  ```
  - If no 3.10–3.12 interpreter is found:
    - **macOS:** Install with `brew install python@3.12` (if Homebrew is present) or guide the user to install Python 3.12 from `https://www.python.org/downloads/`.
    - **Linux (Debian/Ubuntu):** `sudo apt-get update && sudo apt-get install -y python3.12 python3.12-venv` (or `python3.11` / `python3.10` depending on distro).
    - **Linux (Arch):** `sudo pacman -S --needed python` (or install `python312` via `uv python install 3.12` if system Python is 3.13+).
- **Windows (PowerShell or cmd):**
  ```powershell
  foreach ($cmd in @("py -3.12", "py -3.11", "py -3.10", "python")) {
    cmd /c "$cmd -c `"import sys; print(sys.executable, sys.version.split()[0], (3,10) <= sys.version_info[:2] <= (3,12))`"" 2>$null
  }
  ```
  - If missing, install Python 3.12 with `winget install -e --id Python.Python.3.12` (or direct the user to `https://www.python.org/downloads/` and tell them to check **"Add python.exe to PATH"**), then open a fresh shell.

### Step 2: Clone and install (deterministic per OS)

- **macOS:**
  ```bash
  git clone https://github.com/thiagohirano/webcam-eye-aac.git
  cd webcam-eye-aac
  ./install.sh <LANG_CODE>    # e.g. en_US, pt_BR, or es_ES
  ```
- **Linux (Debian/Ubuntu):**
  ```bash
  sudo apt-get update && sudo apt-get install -y libportaudio2
  git clone https://github.com/thiagohirano/webcam-eye-aac.git
  cd webcam-eye-aac
  ./install.sh <LANG_CODE>    # also creates the desktop menu shortcut
  ```
- **Windows (Command Prompt or PowerShell):**
  ```cmd
  git clone https://github.com/thiagohirano/webcam-eye-aac.git
  cd webcam-eye-aac
  install.bat <LANG_CODE>
  ```
  *(If `git` is not installed on Windows, download the repository ZIP from GitHub, extract it, and run `install.bat <LANG_CODE>` inside the extracted folder.)*

### Step 3: Verify with `python -m app.main --check --json`
Run the machine-readable check inside `.venv`:
- macOS / Linux: `.venv/bin/python -m app.main --check --json`
- Windows: `.venv\Scripts\python.exe -m app.main --check --json`

Interpret every field of the JSON output before telling the user the setup is complete:

| Field | Expected value | Action if unexpected |
| --- | --- | --- |
| `platform` | `"darwin"`, `"linux"`, or `"win32"` | Informational; confirms active OS path. |
| `python` / `python_ok` | `3.10.x`–`3.12.x` / `true` | Recreate `.venv` with a Python 3.10–3.12 binary; do not proceed on `python_ok: false`. |
| `dependencies` | All 7 entries (`cv2`, `mediapipe`, `numpy`, `onnxruntime`, `piper_tts`, `PySide6`, `sounddevice`) equal `true` | Re-run `.venv/.../python -m pip install .`; on Linux check `libportaudio2` / Qt system libs. |
| `locales` | Contains `en_US`, `pt_BR`, `es_ES` | Verify working directory is the repo root and `app/locales/*.json` files exist. |
| `models.tracker` | `true` | Run `.venv/.../python -m app.download_models --lang <LANG_CODE>` and re-check. |
| `models.voices` | At least one voice for `<LANG_CODE>` is `true` (`en_US-lessac-medium`, `beatriz`/`rafael`, or `es_ES-davefx-medium`) | Run `.venv/.../python -m app.download_models --lang <LANG_CODE>`; app still speaks via OS TTS fallback if offline. |
| `audio_tools` | Non-empty (`afplay`/`say` on macOS, `pw-play`/`paplay`/`aplay` on Linux, `powershell` on Windows) or `sounddevice` OK | If empty on Linux, install `pipewire-audio` or `libportaudio2`. |
| `qml_ok` | `true` (and no `qml_error` key) | Read `qml_error`; on Linux headless/minimal installs, install `libegl1 libgl1 libxkbcommon0 libxcb-cursor0`. |

### Step 4: Launch and hand off to the user
- macOS / Linux: `./run.sh`
- Windows: double-click `run.bat` (or run `run.bat` in Command Prompt)
- Tell the user three plain-language next steps:
  1. Complete the first-run onboarding wizard (select language, voice, and test camera).
  2. Press **`A`** (Position) to center the face inside the green oval.
  3. Press **`K`** for 15-second calibration (later, press **`Z`** for 3-second quick recentering).

### Step 5: Troubleshooting checklist
- **Camera permission on macOS:** If the camera preview stays black or reports no camera, guide the user to **System Settings -> Privacy & Security -> Camera**, enable access for **Terminal** (or the app/IDE launching Python), and restart Olhar AAC.
- **Wrong webcam / multiple cameras:** Press **`A`** inside the app to switch the camera index, or close Zoom/Teams/Meet/browser tabs using the webcam.
- **Linux audio (`PortAudio` / silence):** Install `sudo apt-get install -y libportaudio2` on Debian/Ubuntu (or `pipewire-alsa` / `pipewire-pulse` on PipeWire systems). On headless Linux servers/CI without a sound server, start a dummy PulseAudio daemon (`pulseaudio --start --exit-idle-time=-1`) before running diagnostics or tests.
- **Windows `PATH` / `python` not recognized:** Confirm the user checked *"Add python.exe to PATH"* in the Python installer or use the Windows Python Launcher (`py -3.12 -m venv .venv`). Always open a new Command Prompt / PowerShell window after installing Python so updated `PATH` variables take effect.

---

## Non-Negotiable Invariants

1. **100% Offline Runtime:** Never require network access during communication. Network calls are strictly limited to explicit user-initiated model/voice downloads in `app/download_models.py`.
2. **Cross-Platform Isolation:** Keep all OS-specific calls (Linux / macOS / Windows) encapsulated in `app/platform_utils.py`. Never hardcode `/dev/video0`, `pw-play`, `wpctl`, or `/sys/...` elsewhere.
3. **Privacy First:** Never commit patient names, session recordings, logs, webcam captures, or personal absolute paths. User state lives only under local `data/` (gitignored).
4. **AAC Safety & Muscle Memory:**
   - Do **not** hijack Look-UP on the `home` screen (prevents accidental triggers when reading the top status bar).
   - Keep `home` at 4 balanced categories (2 looks to reach any section) and `yesno` at 2 pure choices (1 look).
   - Keep natural blink pause (<400ms) in `EyeTracker.update_gestures` so blinking never wipes dwell progress.
5. **Locale Parity:** Every JSON file in `app/locales/` must define the exact same `ui` key set as `en_US.json`, plus `alphabet_left`, `alphabet_right`, `base_words`, `home_items`, `yesno`, `presets_meta`, `presets` (`hospital_traqueo`, `hospital_geral`, `casa`), `missions` (10 items), and `default_voices`. The test suite enforces this automatically.
6. **Zero QML Warnings:** Any change to `app/qml/Main.qml` or `app/controller.py` properties must pass `test_qml_loads_cleanly_and_switches_languages` with zero Qt/QML warnings.

---

## Common Recipes

### Adding a New Language (e.g. French `fr_FR` or Italian `it_IT`)
1. Copy `app/locales/en_US.json` to `app/locales/<locale_code>.json` (e.g. `fr_FR.json`).
2. Translate `name`, `espeak_voice`, `alphabet_left`, `alphabet_right`, `base_words`, `ui`, `home_items`, `yesno`, `presets_meta`, `presets`, `missions`, and `default_voices`.
3. Optionally add the Piper voice entry to `PIPER_VOICE_CATALOG` and `LANGUAGE_DEFAULT_VOICES` in `app/download_models.py` so users can download it in 1 click inside the UI.
4. Run `.venv/bin/pytest -v` — schema parity and QML loading are validated automatically.

### Adding a New Clinical Phrase Preset
1. Add the preset metadata to `presets_meta` and its cards list to `presets` in every file under `app/locales/*.json`.
2. Verify all cards have `id`, `label`, `speak`, and `category` (`urgente`, `dor`, `temperatura`, or `conversa`).
3. Run the test suite to verify.

### Testing Without a Webcam
- Use keyboard arrows `←` `→` `↑` (and `Space` in Auto-Scan mode, `Enter` to speak typed text) or click any panel with the mouse.
- Run headless QML checks with `QT_QPA_PLATFORM=offscreen`.
