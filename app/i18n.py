from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

BUILTIN_LOCALES_DIR = Path(__file__).resolve().parent / "locales"
DEFAULT_LOCALE = "en_US"


@dataclass(frozen=True)
class LocalePack:
    code: str
    name: str
    espeak_voice: str
    alphabet_left: list[str]
    alphabet_right: list[str]
    base_words: list[tuple[str, float]]
    ui: dict[str, str]
    home_items: list[dict[str, Any]]
    yesno: dict[str, str]
    presets_meta: list[dict[str, str]]
    presets: dict[str, list[dict[str, Any]]]
    missions: list[dict[str, str]]
    default_voices: list[dict[str, str]]


class _SafeDict(dict):
    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


class LocaleManager:
    """Pluggable JSON locale manager with automatic discovery and safe fallback."""

    def __init__(self, extra_dirs: Optional[list[Path]] = None, initial_code: str = DEFAULT_LOCALE):
        self._packs: dict[str, LocalePack] = {}
        self._dirs: list[Path] = [BUILTIN_LOCALES_DIR]
        if extra_dirs:
            for d in extra_dirs:
                if d not in self._dirs:
                    self._dirs.append(d)
        self.reload()
        self._code: str = initial_code if initial_code in self._packs else self._fallback_code()

    def _fallback_code(self) -> str:
        if DEFAULT_LOCALE in self._packs:
            return DEFAULT_LOCALE
        if "pt_BR" in self._packs:
            return "pt_BR"
        return next(iter(self._packs), DEFAULT_LOCALE)

    def reload(self) -> None:
        self._packs.clear()
        for directory in self._dirs:
            if not directory.exists():
                continue
            for path in sorted(directory.glob("*.json")):
                try:
                    raw = json.loads(path.read_text(encoding="utf-8"))
                    if not isinstance(raw, dict):
                        continue
                    code = str(raw.get("code") or path.stem).strip()
                    if not code:
                        continue
                    base_words = [
                        (str(item[0]), float(item[1]))
                        for item in raw.get("base_words", [])
                        if isinstance(item, (list, tuple)) and len(item) >= 2
                    ]
                    pack = LocalePack(
                        code=code,
                        name=str(raw.get("name", code)),
                        espeak_voice=str(raw.get("espeak_voice", code.lower().replace("_", "-"))),
                        alphabet_left=[str(c) for c in raw.get("alphabet_left", list("ABCDEFGHIJKL"))],
                        alphabet_right=[str(c) for c in raw.get("alphabet_right", list("MNOPQRSTUVWXYZ"))],
                        base_words=base_words,
                        ui={str(k): str(v) for k, v in raw.get("ui", {}).items()},
                        home_items=list(raw.get("home_items", [])),
                        yesno={str(k): str(v) for k, v in raw.get("yesno", {}).items()},
                        presets_meta=list(raw.get("presets_meta", [])),
                        presets={str(k): list(v) for k, v in raw.get("presets", {}).items()},
                        missions=list(raw.get("missions", [])),
                        default_voices=list(raw.get("default_voices", [])),
                    )
                    self._packs[code] = pack
                except Exception:
                    continue

    @property
    def code(self) -> str:
        return self._code

    @property
    def current(self) -> LocalePack:
        if self._code in self._packs:
            return self._packs[self._code]
        return self._packs[self._fallback_code()]

    def available_languages(self) -> list[dict[str, str]]:
        # Keep built-in primary order first, then any community locales alphabetically
        preferred = ("en_US", "pt_BR", "es_ES")
        ordered: list[str] = [c for c in preferred if c in self._packs]
        ordered.extend(sorted(c for c in self._packs if c not in ordered))
        return [{"code": c, "name": self._packs[c].name} for c in ordered]

    def set_language(self, code: str) -> bool:
        if code in self._packs:
            self._code = code
            return True
        return False

    def get_pack(self, code: str) -> LocalePack:
        if code in self._packs:
            return self._packs[code]
        return self.current

    def t(self, key: str, **kwargs: Any) -> str:
        val = self.current.ui.get(key)
        if val is None and DEFAULT_LOCALE in self._packs:
            val = self._packs[DEFAULT_LOCALE].ui.get(key)
        if val is None and "pt_BR" in self._packs:
            val = self._packs["pt_BR"].ui.get(key)
        if val is None:
            val = key
        if kwargs:
            try:
                return val.format_map(_SafeDict(**kwargs))
            except Exception:
                return val
        return val

    def ui_map(self) -> dict[str, str]:
        merged: dict[str, str] = {}
        if "pt_BR" in self._packs:
            merged.update(self._packs["pt_BR"].ui)
        if DEFAULT_LOCALE in self._packs:
            merged.update(self._packs[DEFAULT_LOCALE].ui)
        merged.update(self.current.ui)
        return merged
