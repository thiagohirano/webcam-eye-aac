#!/usr/bin/env python3
"""Summarize recorded UX + eye-tracking test sessions for fast iteration."""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path


def analyze(session_dir: Path) -> None:
    events_path = session_dir / "events.jsonl"
    if not events_path.exists():
        print(f"No events.jsonl in {session_dir}")
        return

    events = [json.loads(line) for line in events_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    fb_path = session_dir / "feedback.json"
    feedback = json.loads(fb_path.read_text(encoding="utf-8")) if fb_path.exists() else {}

    gestures = [e for e in events if e["kind"] == "gesture"]
    aborts = [e for e in events if e["kind"] == "dwell_abort"]
    markers = [e for e in events if e["kind"] == "friction_marker"]
    screens = [e for e in events if e["kind"] == "screen"]
    spoken = [e for e in events if e["kind"] == "spoken"]
    typed = [e for e in events if e["kind"] == "typed"]
    snaps = [e for e in events if e["kind"] == "snapshot"]
    missions = [e for e in events if e["kind"] in ("mission_complete", "mission_skipped")]
    duration = events[-1]["t"] if events else 0.0

    # Hesitation intervals between consecutive gestures
    gaps = [round(gestures[i]["t"] - gestures[i - 1]["t"], 2) for i in range(1, len(gestures))]
    slow_gaps = [(gestures[i]["t"], gaps[i - 1], gestures[i].get("screen", "")) for i in range(1, len(gestures)) if gaps[i - 1] >= 4.0]

    print(f"\n==================== {session_dir.name} ====================")
    print(f"Duração: {duration:.1f}s | Gestos: {len(gestures)} ({dict(Counter(g.get('gesture') for g in gestures))})")
    print(f"Dwells abortados (>35%): {len(aborts)} ({dict(Counter(a.get('direction') for a in aborts))})")
    print(f"Telas visitadas: {len(screens)} | Letras/Palavras digitadas: {len(typed)} | Frases faladas: {len(spoken)}")
    if missions:
        print("Boletim do Teste Guiado:")
        for m in missions:
            status = "✓ OK" if m["kind"] == "mission_complete" else "✗ PULADO/TRAVOU"
            print(
                f"  {m['index']}. [{status}] {m['instruction']} — "
                f"{m['duration_s']}s | {m['gestures']} gestos | {m['aborts']} aborts"
            )
    if gaps:
        print(f"Tempo entre gestos: mediana={sorted(gaps)[len(gaps)//2]:.2f}s | máx={max(gaps):.2f}s")
    if slow_gaps:
        print(f"Hesitações >= 4s: {slow_gaps[:8]}")
    if markers:
        print("Marcadores de atrito (M):")
        for m in markers:
            print(f"  - t={m['t']:.1f}s tela={m.get('screen')} nota={m.get('note', '')}")
    if spoken:
        print("Frases faladas:")
        for s in spoken:
            print(f"  - t={s['t']:.1f}s: {s.get('text')}")
    if feedback:
        print(f"Feedback: tarefa={feedback.get('task')!r} | nota={feedback.get('rating')}/5 | áudio={feedback.get('has_voice_note')}")
        if feedback.get("notes"):
            print(f"  Notas: {feedback['notes']}")
    print(f"Snapshots ({len(snaps)}): {session_dir / 'snapshots'}")
    if (session_dir / "webcam.mp4").exists():
        print(f"Webcam video: {session_dir / 'webcam.mp4'}")


def main() -> None:
    base = Path(__file__).resolve().parent.parent / "sessions"
    if len(sys.argv) > 1:
        analyze(Path(sys.argv[1]))
        return
    dirs = sorted(base.glob("session_*"))
    if not dirs:
        print("Nenhuma sessão gravada em", base)
        return
    analyze(dirs[-1])


if __name__ == "__main__":
    main()
