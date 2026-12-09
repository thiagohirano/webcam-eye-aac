# Olhar AAC

[Leia em Português (Brasil)](README.pt-BR.md)

**Free, open-source, 100% offline eye-gaze Augmentative and Alternative Communication (AAC) desktop app that runs with a standard webcam.**

Created by **Thiago Hirano** to help a person with Guillain-Barré syndrome who can only move their eyes. The goal is to provide fast, private, zero-cost bedside and home communication on Linux, macOS, and Windows without expensive dedicated eye-tracking hardware.

---

## Install with an AI Agent

If you are a caregiver or family member and do not want to deal with terminals, copy and paste this prompt into an AI assistant with terminal access (Claude Code, Codex, Cursor, Windsurf, or ChatGPT with local shell):

```text
Please install and verify Olhar AAC (https://github.com/thiagohirano/webcam-eye-aac) on this computer.
Read AGENTS.md and follow the "Assisted Installation Playbook" section step by step for my operating system.
Set the language to English (en_US) [or change to pt_BR / es_ES], check Python 3.10-3.12, download the offline models, run `python -m app.main --check --json` to confirm everything is ready, and tell me how to open the app in plain language.
```

---

## Key features

- **Standard webcam only:** Works with built-in laptop webcams or USB cameras (720p recommended). No proprietary eye-tracking bar required.
- **100% offline and private:** After a one-time model download (through the app UI or CLI), no video, audio, calibration data, or spoken phrases leave the computer.
- **Cross-platform (Linux, macOS, Windows):** Native Qt6/QML interface with local audio playback and one-step setup scripts (`install.sh` and `install.bat`).
- **Pluggable multi-language support:** Ships with **English (`en_US`, default)**, **Portuguese (`pt_BR`)**, and **Spanish (`es_ES`)**, each with its own alphabet, word prediction dictionary, clinical presets, and offline neural voices. Add a new language by placing a single JSON file in `locales/`.
- **Low ocular fatigue:** Binary-split **Halves** mode (Left / Right / Up), A-Z binary-split keyboard with word prediction, natural blink pause (blinking never resets dwell progress), one-click **Tired Day** pacing, and gaze-triggered **Repeat last phrase**.
- **Hospital bedside ready:** First-run onboarding wizard, automatic low-light night boost (CLAHE), 3D head-pose compensation, **3-second quick center recalibration (`Z`)**, dark rest screen (`P`), loud help alert chime, low-battery warning, and out-of-frame face alert.
- **Customizable voices and phrases:** Offline neural voices (Piper multi-language + Canora *Beatriz*/*Rafael* for Portuguese + OS TTS fallback), speech speed control (`0.70x` to `1.40x`), clinical presets (*ICU / Tracheostomy*, *General Hospital*, *Home / Everyday*), and a phrase manager with JSON export and import.

---

## Medical disclaimer

**Olhar AAC** is open-source assistive communication software. **It is not a certified medical device** and **does not replace** hospital nurse-call systems, vital-sign monitors, or emergency clinical protocols.

---

## Platform status (Omarchy / Linux, macOS, Windows)

Olhar AAC was **developed, tested, and used in real bedside conditions on Linux ([Omarchy](https://omarchy.org/) / Arch Linux + Hyprland)**, running on a dedicated machine fully configured around this application.

The codebase was then **ported to macOS and Windows** (with automated CI tests passing on all three platforms), but macOS and Windows have had much less real-world testing than Omarchy. Minor OS-specific adjustments (such as camera permissions, audio routing, fullscreen, or power management) may still be needed — issues and pull requests from macOS, Windows, and other Linux distributions are very welcome!

---

## Quick install (Linux, macOS, Windows)

### Prerequisites

- Python **3.10, 3.11, or 3.12** ([python.org](https://www.python.org/downloads/). On Windows, check *"Add python.exe to PATH"*.)
- A built-in or USB webcam (720p recommended)
- Internet access **once** to install packages and download offline models (~70 to 120 MB depending on language)

### Recommended option (1 command / 1 click)

**Linux / macOS:**
```bash
git clone https://github.com/thiagohirano/webcam-eye-aac.git
cd webcam-eye-aac
./install.sh          # default: en_US (or ./install.sh pt_BR / ./install.sh es_ES)
./run.sh
```
> **Linux (Debian/Ubuntu):** If PipeWire (`pw-play`) is not installed, run `sudo apt install libportaudio2`.

**Windows:**
1. Download or clone the repository.
2. Double-click **`install.bat`** (creates `.venv`, installs dependencies, and downloads the offline English models automatically). To install another language, run `install.bat pt_BR` or `install.bat es_ES` from Command Prompt.
3. Double-click **`run.bat`** to start Olhar AAC.

### Downloading additional models and voices

You can download models and voices directly inside the app (top banner or Caregiver panel `C`), or from the terminal:

```bash
python -m app.download_models --lang en_US   # or pt_BR, es_ES, all
python -m app.download_models --voice en_US-ryan-medium
```

---

## Quick guide for caregivers and clinicians (3 steps)

1. **Position (`A`):** Click **Position** in the top bar and adjust the laptop stand until the user's face sits inside the oval guide and the status turns **green**.
2. **Calibrate (`K` or `Z`):** Run **Calibrate (`K`, 15s)** on first setup or after moving the stand. If the person only shifted slightly on the pillow, press **`Z` (Center, 3s)** to recenter quickly.
3. **Communicate:**
   - **Look Left / Right:** Selects the highlighted half of the screen.
   - **Look Up:** Goes back one step (or, in the keyboard with typed text, opens the menu to **Speak Phrase**).
   - **Center (green dot):** Neutral resting zone.

### Caregiver keyboard shortcuts

| Key | Action |
| --- | --- |
| `A` | Open positioning assistant and camera selector |
| `Z` | Quick 3-second center recalibration |
| `K` | Start full guided calibration (15s) |
| `R` | Repeat last spoken phrase |
| `C` | Open caregiver panel (language, voice, speed, phrases, pacing) |
| `P` | Pause / dark Rest Mode |
| `H` | Return to Main Menu |
| `F11` | Toggle fullscreen / windowed mode |
| `←` `→` `↑` | Simulate eye gestures with the keyboard |
| `Esc` | Close the open modal or dialog |

---

## Adding a new language

Olhar AAC discovers languages automatically from JSON files in `app/locales/` (or a root `locales/` folder):

1. Copy `app/locales/en_US.json` to `app/locales/<code>.json` (for example, `fr_FR.json`, `de_DE.json`, or `it_IT.json`).
2. Translate `ui`, the alphabet (`alphabet_left` and `alphabet_right`), common words (`base_words`), and phrase presets.
3. Optionally drop a [Piper](https://huggingface.co/rhasspy/piper-voices) neural voice pair (`.onnx` + `.onnx.json`) into `models/`. The app detects it automatically.
4. Validate schema parity by running `pytest -v`.

---

## Privacy

- **No network traffic during use:** Communication runs 100% locally.
- **Local-only state:** Settings, calibration data, custom phrases, and cached audio stay inside the gitignored `data/` folder.
- **Opt-in UX recording:** Session recording (telemetry and optional webcam video for tuning accuracy) is off by default and writes only to local `sessions/` when started manually.

---

## Project architecture

```text
webcam-eye-aac/
├── app/
│   ├── main.py              # Qt6/QML entrypoint + --check [--json] diagnostics
│   ├── controller.py        # Bridge between EyeTracker, TTS, AAC logic, i18n, and QML
│   ├── eye_tracker.py       # Eye tracking (MediaPipe + One-Euro + dwell + 3D head pose)
│   ├── aac_logic.py         # Multi-language binary-split keyboard, prediction, and phrase store
│   ├── i18n.py              # Pluggable JSON locale manager
│   ├── locales/             # Built-in locale packs (en_US.json, pt_BR.json, es_ES.json)
│   ├── tts_engine.py        # Offline TTS (Piper multi-language + Canora pt-BR + OS fallback)
│   ├── platform_utils.py    # OS-specific layer (camera, audio, volume, battery, sleep inhibit)
│   ├── session_recorder.py  # Optional local UX telemetry recorder
│   ├── download_models.py   # CLI and in-app offline model downloader with SHA-256 checks
│   └── qml/Main.qml         # Qt Quick (QML) desktop interface
├── install.sh / install.bat # One-step installers for Linux/macOS and Windows
├── run.sh / run.bat         # Launchers with crash-recovery watchdog
├── ops/                     # Optional Linux scripts (.desktop shortcut and dedicated host setup)
├── tests/                   # Automated tests, locale parity checks, and headless QML validation
├── tools/                   # Offline calibration recording and tracker benchmark utilities
└── AGENTS.md                # Technical guide, invariants, and Assisted Installation Playbook
```

---

## Tests and diagnostics

```bash
# Fast non-GUI check of dependencies, locales, models, voices, and QML
python -m app.main --check --json

# Full automated test suite (includes locale parity and headless QML warning checks)
pip install -e ".[dev]" && pytest -v
```

See [CONTRIBUTING.md](CONTRIBUTING.md), [AGENTS.md](AGENTS.md), [SECURITY.md](SECURITY.md), and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) for project guidelines.

---

## Credits and third-party licenses

- **Olhar AAC source code:** [GNU GPL v3.0](LICENSE)
- **MediaPipe Face Landmarker:** Google AI Edge (Apache-2.0)
- **Canora Portuguese TTS (Beatriz & Rafael):** EmpirioLabs AI (Apache-2.0)
- **Piper TTS and voices:** Rhasspy / OHF-Voice (MIT / CC-BY, with `espeak-ng` under GPL-3.0)
- **PySide6 (Qt for Python):** The Qt Company (LGPL-3.0)
