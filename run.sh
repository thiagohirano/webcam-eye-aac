#!/usr/bin/env bash
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"
mkdir -p "$DIR/logs"
LOG="$DIR/logs/olhar.log"

# Rotate log if > 2MB (compatible with both GNU/Linux and BSD/macOS stat)
if [[ -f "$LOG" ]]; then
  LOG_SIZE="$(stat -c%s "$LOG" 2>/dev/null || stat -f%z "$LOG" 2>/dev/null || echo 0)"
  if [[ "$LOG_SIZE" -gt 2097152 ]]; then
    mv -f "$LOG" "$LOG.1"
  fi
fi

PYTHON_BIN="$DIR/.venv/bin/python"
if [[ ! -x "$PYTHON_BIN" ]]; then
  PYTHON_BIN="$(command -v python3 || command -v python)"
fi

# Optional Linux desktop hooks (Omarchy / Hyprland / WirePlumber).
# Skipped automatically when those tools are not installed, or when OLHAR_SKIP_DESKTOP_HOOKS=1.
PREV_STAY_AWAKE="0"
PREV_DND="off"

enter_desktop_hooks() {
  [[ "${OLHAR_SKIP_DESKTOP_HOOKS:-0}" == "1" ]] && return 0

  if [[ -f "${HOME}/.local/state/omarchy/indicators/stay-awake" ]]; then
    PREV_STAY_AWAKE="1"
  fi
  if command -v omarchy-shell >/dev/null 2>&1; then
    PREV_DND="$(omarchy-shell notifications isDnd 2>/dev/null || echo off)"
  fi

  if command -v omarchy >/dev/null 2>&1; then
    omarchy toggle idle stay-awake >/dev/null 2>&1 || true
  fi
  if command -v omarchy-shell >/dev/null 2>&1; then
    omarchy-shell notifications setDnd on >/dev/null 2>&1 || true
    omarchy-shell -q omarchy.indicators refresh >/dev/null 2>&1 || true
  fi
  if command -v hyprctl >/dev/null 2>&1; then
    hyprctl keyword misc:focus_on_activate false >/dev/null 2>&1 || true
    hyprctl keyword misc:on_focus_under_fullscreen 0 >/dev/null 2>&1 || true
  fi
  if command -v wpctl >/dev/null 2>&1; then
    wpctl set-mute @DEFAULT_AUDIO_SINK@ 0 >/dev/null 2>&1 || true
  fi
}

leave_desktop_hooks() {
  [[ "${OLHAR_SKIP_DESKTOP_HOOKS:-0}" == "1" ]] && return 0

  if command -v hyprctl >/dev/null 2>&1; then
    hyprctl keyword misc:focus_on_activate true >/dev/null 2>&1 || true
    hyprctl keyword misc:on_focus_under_fullscreen 1 >/dev/null 2>&1 || true
  fi
  if [[ "$PREV_STAY_AWAKE" == "0" ]] && command -v omarchy >/dev/null 2>&1; then
    omarchy toggle idle allow-idle >/dev/null 2>&1 || true
  fi
  if [[ "$PREV_DND" != "on" ]] && command -v omarchy-shell >/dev/null 2>&1; then
    omarchy-shell notifications setDnd off >/dev/null 2>&1 || true
    omarchy-shell -q omarchy.indicators refresh >/dev/null 2>&1 || true
  fi
}

trap leave_desktop_hooks EXIT INT TERM
enter_desktop_hooks

run_app() {
  if command -v systemd-inhibit >/dev/null 2>&1; then
    systemd-inhibit \
      --what=idle:sleep:handle-lid-switch \
      --who="Olhar AAC" \
      --why="Comunicação ocular ativa no leito hospitalar" \
      "$PYTHON_BIN" -m app.main "$@"
  elif command -v caffeinate >/dev/null 2>&1; then
    caffeinate -diu "$PYTHON_BIN" -m app.main "$@"
  else
    "$PYTHON_BIN" -m app.main "$@"
  fi
}

# Self-healing watchdog: clean exit (0) stops normally; unexpected crash restarts automatically
while true; do
  echo "[$(date '+%Y-%m-%dT%H:%M:%S')] Starting Olhar AAC..." >> "$LOG"
  set +e
  run_app "$@" 2>> "$LOG"
  rc=$?
  set -e
  echo "[$(date '+%Y-%m-%dT%H:%M:%S')] Olhar AAC exited with code $rc" >> "$LOG"
  if [[ "$rc" -eq 0 || "$rc" -eq 130 || "$rc" -eq 143 ]]; then
    exit 0
  fi
  sleep 2
done
