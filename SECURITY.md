# Security Policy

## Reporting a Vulnerability

If you discover a security or privacy issue in Olhar AAC, please report it privately using GitHub Security Advisories:

https://github.com/thiagohirano/webcam-eye-aac/security/advisories/new

Please do **not** open a public issue with exploit details or sensitive data. Include:

- Steps to reproduce the issue
- Affected operating system and Python version
- Potential impact on offline execution, model integrity, or user privacy

## Security & Privacy Guarantees

- **100% offline communication:** No webcam frames, audio, calibration data, or spoken phrases are sent over the network.
- **Explicit downloads only:** Network requests happen only when the user explicitly downloads offline models or voices through `app/download_models.py` or the in-app download buttons.
- **Integrity checks for executable assets:** Executable assets such as `canora/g2p_pt.py` are pinned to immutable revisions and verified by SHA-256 checksum both on download and before loading.
- **Local-only user state:** Personal phrases, calibration profiles, logs, and optional UX recordings stay in gitignored local folders (`data/`, `logs/`, `sessions/`, `recordings/`).
