from __future__ import annotations

import argparse
import hashlib
import sys
import threading
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional


@dataclass(frozen=True)
class ModelAsset:
    rel_path: str
    url: str
    description: str
    sha256: Optional[str] = None
    group: str = "core"


TRACKER_ASSET = ModelAsset(
    rel_path="face_landmarker.task",
    url="https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task",
    description="MediaPipe Face Landmarker (Apache-2.0, ~3.6 MB)",
    sha256="64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff",
    group="core",
)

CANORA_REVISION = "31b9c7c904c196c84c530df7d3211e64dc8cd4b4"
CANORA_G2P_SHA256 = "bd9988877cd638589e689cb5ae92d4b86fb529e6f34ebfc588f1e94b6f68d117"
_CANORA_BASE_URL = f"https://huggingface.co/empiriolabsai/canora-portuguese/resolve/{CANORA_REVISION}"

CANORA_BASE_ASSETS: tuple[ModelAsset, ...] = (
    ModelAsset(
        rel_path="canora/model_quantized.onnx",
        url=f"{_CANORA_BASE_URL}/onnx/model_quantized.onnx",
        description="Canora Portuguese int8 ONNX TTS (~115 MB)",
        group="canora",
    ),
    ModelAsset(
        rel_path="canora/config.json",
        url=f"{_CANORA_BASE_URL}/config.json",
        description="Canora Portuguese config.json",
        group="canora",
    ),
    ModelAsset(
        rel_path="canora/g2p_pt.py",
        url=f"{_CANORA_BASE_URL}/g2p_pt.py",
        description="Canora Portuguese G2P module",
        sha256=CANORA_G2P_SHA256,
        group="canora",
    ),
)

CANORA_VOICE_ASSETS: dict[str, ModelAsset] = {
    "beatriz": ModelAsset(
        rel_path="canora/beatriz.bin",
        url=f"{_CANORA_BASE_URL}/voices/beatriz.bin",
        description="Canora Beatriz voice (pt-BR female)",
        group="canora",
    ),
    "rafael": ModelAsset(
        rel_path="canora/rafael.bin",
        url=f"{_CANORA_BASE_URL}/voices/rafael.bin",
        description="Canora Rafael voice (pt-BR male)",
        group="canora",
    ),
}

CORE_ASSETS: tuple[ModelAsset, ...] = (
    TRACKER_ASSET,
    *CANORA_BASE_ASSETS,
    CANORA_VOICE_ASSETS["beatriz"],
    CANORA_VOICE_ASSETS["rafael"],
)


def _piper_pair(lang_family: str, locale: str, speaker: str, quality: str, desc: str) -> tuple[ModelAsset, ModelAsset]:
    stem = f"{locale}-{speaker}-{quality}"
    base = f"https://huggingface.co/rhasspy/piper-voices/resolve/main/{lang_family}/{locale}/{speaker}/{quality}/{stem}"
    return (
        ModelAsset(rel_path=f"{stem}.onnx", url=f"{base}.onnx", description=f"Piper {desc} (~63 MB)", group="piper"),
        ModelAsset(rel_path=f"{stem}.onnx.json", url=f"{base}.onnx.json", description=f"Piper {desc} config", group="piper"),
    )


PIPER_VOICE_CATALOG: dict[str, tuple[ModelAsset, ModelAsset]] = {
    "pt_BR-faber-medium": _piper_pair("pt", "pt_BR", "faber", "medium", "pt-BR Faber"),
    "en_US-lessac-medium": _piper_pair("en", "en_US", "lessac", "medium", "English US Lessac (Female)"),
    "en_US-ryan-medium": _piper_pair("en", "en_US", "ryan", "medium", "English US Ryan (Male)"),
    "es_ES-davefx-medium": _piper_pair("es", "es_ES", "davefx", "medium", "Spanish Davefx (Male)"),
    "es_ES-sharvard-medium": _piper_pair("es", "es_ES", "sharvard", "medium", "Spanish Sharvard"),
}

PIPER_ASSETS: tuple[ModelAsset, ...] = PIPER_VOICE_CATALOG["pt_BR-faber-medium"]

LANGUAGE_DEFAULT_VOICES: dict[str, tuple[str, ...]] = {
    "pt_BR": ("beatriz", "rafael"),
    "en_US": ("en_US-lessac-medium",),
    "es_ES": ("es_ES-davefx-medium",),
}


def assets_for_voice(voice_id: str) -> list[ModelAsset]:
    if voice_id in CANORA_VOICE_ASSETS:
        return [*CANORA_BASE_ASSETS, CANORA_VOICE_ASSETS[voice_id]]
    if voice_id in PIPER_VOICE_CATALOG:
        return list(PIPER_VOICE_CATALOG[voice_id])
    return []


def is_voice_installed(voice_id: str, models_dir: Path) -> bool:
    if voice_id in CANORA_VOICE_ASSETS:
        needed = [*CANORA_BASE_ASSETS, CANORA_VOICE_ASSETS[voice_id]]
        return all((models_dir / a.rel_path).exists() and (models_dir / a.rel_path).stat().st_size > 0 for a in needed)
    for base in (models_dir, models_dir / "piper"):
        onnx = base / f"{voice_id}.onnx"
        cfg = base / f"{voice_id}.onnx.json"
        if onnx.exists() and onnx.stat().st_size > 0 and cfg.exists():
            return True
    return False


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


class DownloadCancelled(Exception):
    pass


ProgressCallback = Callable[[str, int, int, float], None]


def download_asset(
    asset: ModelAsset,
    models_dir: Path,
    force: bool = False,
    progress_cb: Optional[ProgressCallback] = None,
    cancel_event: Optional[threading.Event] = None,
    quiet: bool = False,
) -> Path:
    dest = models_dir / asset.rel_path
    dest.parent.mkdir(parents=True, exist_ok=True)

    if dest.exists() and dest.stat().st_size > 0 and not force:
        if asset.sha256 is None or sha256_file(dest) == asset.sha256:
            if not quiet:
                print(f"[ok]   {asset.rel_path} (already exists)")
            if progress_cb:
                sz = dest.stat().st_size
                progress_cb(asset.description, sz, sz, 1.0)
            return dest

    if not quiet:
        print(f"[downloading] {asset.description} -> {dest}")
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(asset.url, headers={"User-Agent": "olhar-aac-model-downloader/0.2"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp, tmp.open("wb") as out:
            total = int(resp.headers.get("Content-Length") or 0)
            downloaded = 0
            while True:
                if cancel_event is not None and cancel_event.is_set():
                    raise DownloadCancelled("Download cancelled by user")
                buf = resp.read(256 * 1024)
                if not buf:
                    break
                out.write(buf)
                downloaded += len(buf)
                frac = min(1.0, downloaded / total) if total > 0 else 0.0
                if progress_cb:
                    progress_cb(asset.description, downloaded, total, frac)
                if total > 0 and not quiet:
                    pct = frac * 100.0
                    mb_done = downloaded / (1024 * 1024)
                    mb_total = total / (1024 * 1024)
                    print(f"\r       {pct:5.1f}% ({mb_done:.1f}/{mb_total:.1f} MB)", end="", flush=True)
            if total > 0 and not quiet:
                print()

        if asset.sha256 is not None:
            actual = sha256_file(tmp)
            if actual != asset.sha256:
                tmp.unlink(missing_ok=True)
                raise ValueError(f"Invalid checksum for {asset.rel_path}: expected {asset.sha256}, got {actual}")

        tmp.replace(dest)
        if progress_cb:
            sz = dest.stat().st_size
            progress_cb(asset.description, sz, sz, 1.0)
        return dest
    except Exception:
        tmp.unlink(missing_ok=True)
        raise


def _download_asset_list(
    assets: list[ModelAsset],
    models_dir: Path,
    force: bool = False,
    progress_cb: Optional[ProgressCallback] = None,
    cancel_event: Optional[threading.Event] = None,
    quiet: bool = False,
) -> None:
    models_dir.mkdir(parents=True, exist_ok=True)
    # Deduplicate by rel_path preserving order
    unique: list[ModelAsset] = []
    seen: set[str] = set()
    for a in assets:
        if a.rel_path not in seen:
            seen.add(a.rel_path)
            unique.append(a)

    n = max(len(unique), 1)
    for idx, asset in enumerate(unique):
        if cancel_event is not None and cancel_event.is_set():
            raise DownloadCancelled("Download cancelled by user")

        def _wrapped_cb(desc: str, done: int, total: int, frac: float, _i: int = idx) -> None:
            if progress_cb:
                overall = (_i + frac) / n
                progress_cb(desc, done, total, overall)

        download_asset(
            asset,
            models_dir,
            force=force,
            progress_cb=_wrapped_cb if progress_cb else None,
            cancel_event=cancel_event,
            quiet=quiet,
        )


def download_voice_assets(
    voice_id: str,
    models_dir: Path,
    force: bool = False,
    progress_cb: Optional[ProgressCallback] = None,
    cancel_event: Optional[threading.Event] = None,
    quiet: bool = False,
) -> None:
    assets = assets_for_voice(voice_id)
    if not assets:
        raise ValueError(f"Unknown downloadable voice: {voice_id}")
    _download_asset_list(assets, models_dir, force=force, progress_cb=progress_cb, cancel_event=cancel_event, quiet=quiet)


def download_language_bundle(
    lang_code: str,
    models_dir: Path,
    include_tracker: bool = True,
    force: bool = False,
    progress_cb: Optional[ProgressCallback] = None,
    cancel_event: Optional[threading.Event] = None,
    quiet: bool = False,
) -> None:
    assets: list[ModelAsset] = [TRACKER_ASSET] if include_tracker else []
    voices = LANGUAGE_DEFAULT_VOICES.get(lang_code, ("en_US-lessac-medium",))
    for vid in voices:
        assets.extend(assets_for_voice(vid))
    _download_asset_list(assets, models_dir, force=force, progress_cb=progress_cb, cancel_event=cancel_event, quiet=quiet)


def download_models(
    models_dir: Path,
    include_piper: bool = False,
    lang: str = "en_US",
    force: bool = False,
    progress_cb: Optional[ProgressCallback] = None,
    cancel_event: Optional[threading.Event] = None,
    quiet: bool = False,
) -> None:
    assets: list[ModelAsset] = [TRACKER_ASSET]
    if lang == "all":
        for vlist in LANGUAGE_DEFAULT_VOICES.values():
            for vid in vlist:
                assets.extend(assets_for_voice(vid))
    else:
        for vid in LANGUAGE_DEFAULT_VOICES.get(lang, LANGUAGE_DEFAULT_VOICES["en_US"]):
            assets.extend(assets_for_voice(vid))
    if include_piper:
        assets.extend(PIPER_ASSETS)
    _download_asset_list(assets, models_dir, force=force, progress_cb=progress_cb, cancel_event=cancel_event, quiet=quiet)


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Download the offline models required for Olhar AAC (MediaPipe + Piper/Canora)."
    )
    default_dir = Path(__file__).resolve().parent.parent / "models"
    parser.add_argument(
        "--models-dir",
        type=Path,
        default=default_dir,
        help=f"Target directory for downloaded models (default: {default_dir})",
    )
    parser.add_argument(
        "--lang",
        default="en_US",
        help="Language voice bundle to download: en_US, pt_BR, es_ES, or all (default: en_US).",
    )
    parser.add_argument(
        "--voice",
        default="",
        help="Download a specific voice (e.g. en_US-lessac-medium, beatriz, rafael, es_ES-davefx-medium).",
    )
    parser.add_argument(
        "--with-piper",
        action="store_true",
        help="Also download the fallback Piper pt_BR-faber-medium voice (~63 MB).",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-download all files even if they already exist.",
    )
    args = parser.parse_args(argv)

    try:
        if args.voice:
            download_asset(TRACKER_ASSET, args.models_dir, force=args.force)
            download_voice_assets(args.voice, args.models_dir, force=args.force)
        else:
            download_models(args.models_dir, include_piper=args.with_piper, lang=args.lang, force=args.force)
    except Exception as exc:
        print(f"[error] Failed to download models: {exc}", file=sys.stderr)
        return 1

    print("\nAll set! Olhar AAC now runs 100% offline.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
