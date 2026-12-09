# AGENTS.md — Guide for AI Agents & Contributors

This repository is **Olhar AAC**, a 100% offline, cross-platform (Linux, macOS, Windows) webcam eye-gaze Augmentative and Alternative Communication (AAC) desktop app built with Python, MediaPipe, ONNX Runtime / Piper TTS, and Qt6/QML (`PySide6-Essentials`).

---

## Architecture Map

| Path | Responsibility |
| --- | --- |
| `app/main.py` | Qt6/QML entrypoint and `--check [--json]` non-GUI environment/QML diagnostics |
| `app/controller.py` | `AppController` QObject bridging eye tracking, TTS, AAC logic, i18n, downloads, onboarding, and QML |
| `app/eye_tracker.py` | MediaPipe Face Landmarker thread, 3D head-pose compensation, One-Euro filter, leaky-integrator dwell, natural blink pause, full & 3s quick-center calibration, positioning coach |
| `app/aac_logic.py` | `AlphabeticalHalvesKeyboard` (multi-language binary-split A–Z + word prediction) and `PhrasesStore` (presets, add/edit/delete, JSON export/import) |
| `app/i18n.py` | `LocaleManager` auto-discovering `app/locales/*.json` and optional user `locales/*.json` |
| `app/locales/*.json` | Complete locale packs (`pt_BR`, `en_US`, `es_ES`, ...) with UI strings, alphabets, word dictionaries, presets, missions, and voice metadata |
| `app/tts_engine.py` | Multi-language offline TTS (Canora ONNX for `pt_BR`, Piper ONNX for any language, OS native TTS fallback), speech speed control, disk WAV cache, emergency alert chime |
| `app/download_models.py` | Model & voice catalog + CLI / in-app downloader with progress callback, cancellation, and SHA-256 verification |
| `app/platform_utils.py` | **All OS-specific logic** (camera discovery/backends, audio playback/recording, OS TTS fallback, emergency alert unmute/volume, battery status, sleep inhibition) |
| `app/qml/Main.qml` | Complete Qt Quick UI with reactive `ctrl.ui` translations, onboarding modal, caregiver panel, phrase manager, history modal, calibration & positioning overlays |
| `tests/` | Automated unit tests + locale schema/parity guardrails + headless QML validation |

---

## Verification Commands

Always run these after making changes:

```bash
# 1. Full test suite (includes locale schema/parity + headless Main.qml warning check)
.venv/bin/python -m unittest discover -s tests -v
# (or: pytest -v)

# 2. Fast environment & QML syntax diagnostic (machine-readable with --json)
.venv/bin/python -m app.main --check
.venv/bin/python -m app.main --check --json
```

---

## Non-Negotiable Invariants

1. **100% Offline Runtime:** Never require network access during communication. Network calls are strictly limited to explicit user-initiated model/voice downloads in `app/download_models.py`.
2. **Cross-Platform Isolation:** Keep all OS-specific calls (Linux / macOS / Windows) encapsulated in `app/platform_utils.py`. Never hardcode `/dev/video0`, `pw-play`, `wpctl`, or `/sys/...` elsewhere.
3. **Privacy First:** Never commit patient names, session recordings, logs, webcam captures, or personal absolute paths. User state lives only under local `data/` (gitignored).
4. **AAC Safety & Muscle Memory:**
   - Do **not** hijack Look-UP on the `home` screen (prevents accidental triggers when reading the top status bar).
   - Keep `home` at 4 balanced categories (2 looks to reach any section) and `yesno` at 2 pure choices (1 look).
   - Keep natural blink pause (<400ms) in `EyeTracker.update_gestures` so blinking never wipes dwell progress.
5. **Locale Parity:** Every JSON file in `app/locales/` must define the exact same `ui` key set as `pt_BR.json`, plus `alphabet_left`, `alphabet_right`, `base_words`, `home_items`, `yesno`, `presets_meta`, `presets` (`hospital_traqueo`, `hospital_geral`, `casa`), `missions` (10 items), and `default_voices`. The test suite enforces this automatically.
6. **Zero QML Warnings:** Any change to `app/qml/Main.qml` or `app/controller.py` properties must pass `test_qml_loads_cleanly_and_switches_languages` with zero Qt/QML warnings.

---

## Common Recipes

### Adding a New Language (e.g. French `fr_FR` or Italian `it_IT`)
1. Copy `app/locales/en_US.json` to `app/locales/<locale_code>.json` (e.g. `fr_FR.json`).
2. Translate `name`, `espeak_voice`, `alphabet_left`, `alphabet_right`, `base_words`, `ui`, `home_items`, `yesno`, `presets_meta`, `presets`, `missions`, and `default_voices`.
3. Optionally add the Piper voice entry to `PIPER_VOICE_CATALOG` and `LANGUAGE_DEFAULT_VOICES` in `app/download_models.py` so users can download it in 1 click inside the UI.
4. Run `.venv/bin/python -m unittest discover -s tests -v` — schema parity and QML loading are validated automatically.

### Adding a New Clinical Phrase Preset
1. Add the preset metadata to `presets_meta` and its cards list to `presets` in every file under `app/locales/*.json`.
2. Verify all cards have `id`, `label`, `speak`, and `category` (`urgente`, `dor`, `temperatura`, or `conversa`).
3. Run the test suite to verify.

### Testing Without a Webcam
- Use keyboard arrows `←` `→` `↑` (and `Space` in Auto-Scan mode, `Enter` to speak typed text) or click any panel with the mouse.
- Run headless QML checks with `QT_QPA_PLATFORM=offscreen`.
