from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

# Ordered Brazilian Portuguese alphabet (visual alphabetical order = instant scanning!)
PT_ALPHABET_LEFT: list[str] = list("ABCDEFGHIJKL")
PT_ALPHABET_RIGHT: list[str] = list("MNOPQRSTUVWXYZÇ")

# Curated high-frequency pt-BR + hospital/bedside vocabulary for fast word prediction
BASE_PT_WORDS: list[tuple[str, float]] = [
    # Core communication & feelings
    ("ESTOU", 42), ("QUERO", 40), ("PRECISO", 40), ("OBRIGADO", 34), ("OBRIGADA", 34), ("POR FAVOR", 36),
    ("MUITO", 28), ("POUCO", 24), ("AGORA", 32), ("DEPOIS", 24), ("AQUI", 28),
    ("BEM", 32), ("MAL", 26), ("SIM", 35), ("NÃO", 35), ("MAIS", 28), ("MENOS", 24),
    ("TUDO", 24), ("NADA", 22), ("HOJE", 22), ("ONTEM", 16), ("AMANHÃ", 18),
    ("COM", 30), ("SEM", 22), ("PARA", 28), ("QUE", 30), ("COMO", 24), ("ONDE", 22),
    ("QUANDO", 20), ("QUEM", 20), ("QUAL", 18), ("ESSE", 18), ("ESSA", 18), ("ISSO", 22),
    ("MEU", 24), ("MINHA", 26), ("VOCÊ", 28), ("ELES", 16), ("ELA", 20), ("ELE", 20),
    # Hospital / Tracheostomy / Guillain-Barre essentials
    ("DOR", 44), ("ASPIRAR", 42), ("SECREÇÃO", 36), ("TRAQUEO", 34), ("AR", 34),
    ("FALTA", 30), ("RESPIRAR", 30), ("TOSSE", 24), ("ENGASGANDO", 22),
    ("ÁGUA", 36), ("SEDE", 32), ("BOCA", 28), ("SECA", 26), ("MOLHAR", 22),
    ("POSIÇÃO", 34), ("VIRAR", 28), ("LADO", 26), ("DIREITO", 22), ("ESQUERDO", 22),
    ("SUBIR", 24), ("DESCER", 24), ("CAMA", 26), ("TRAVESSEIRO", 26), ("COBERTOR", 24),
    ("FRIO", 34), ("CALOR", 34), ("SUANDO", 20), ("VENTILADOR", 18),
    ("OLHO", 28), ("OLHOS", 28), ("COLÍRIO", 30), ("COÇANDO", 28), ("COÇA", 26),
    ("CABEÇA", 28), ("PESCOÇO", 28), ("PEITO", 26), ("COSTAS", 28), ("BRAÇO", 24),
    ("BRAÇOS", 22), ("PERNA", 24), ("PERNAS", 24), ("PÉ", 22), ("PÉS", 22),
    ("MÃO", 22), ("MÃOS", 22), ("BARRIGA", 22), ("GARGANTA", 24), ("OMBRO", 20),
    ("REMÉDIO", 32), ("MÉDICO", 28), ("MÉDICA", 26), ("ENFERMEIRA", 34), ("ENFERMEIRO", 28),
    ("FISIO", 24), ("FISIOTERAPIA", 20), ("EXAME", 20), ("SONDA", 22), ("ACESSO", 20),
    ("APERTADO", 24), ("APERTANDO", 22), ("MACHUCANDO", 24), ("DESCONFORTO", 24),
    ("INCÔMODO", 22), ("FORMIGANDO", 24), ("CÂIMBRA", 20), ("TONTA", 20), ("ENJOO", 22),
    ("SONO", 28), ("DORMIR", 32), ("DESCANSAR", 30), ("CANSADO", 32), ("CANSADA", 32), ("ACORDADO", 18), ("ACORDADA", 18),
    ("LUZ", 28), ("APAGAR", 26), ("ACENDER", 24), ("BARULHO", 22), ("SILÊNCIO", 22),
    ("MÚSICA", 24), ("CELULAR", 26), ("MENSAGEM", 24), ("FOTO", 18), ("HORAS", 24),
    ("QUE HORAS", 22), ("TELEVISÃO", 18), ("ÓCULOS", 22), ("LÁGRIMA", 18),
    # Family & emotional support
    ("FAMÍLIA", 32), ("MÃE", 30), ("PAI", 28), ("IRMÃ", 24), ("IRMÃO", 24),
    ("AMOR", 26), ("AMIGA", 24), ("AMIGO", 22), ("VISITA", 26), ("CHAMAR", 32),
    ("FICA", 26), ("COMIGO", 28), ("MEDO", 26), ("ANSIOSO", 26), ("ANSIOSA", 26), ("TRISTE", 24),
    ("FELIZ", 22), ("SAUDADE", 26), ("AMO", 26), ("TE AMO", 28), ("CALMA", 24),
    ("CONTA", 22), ("NOVIDADE", 20), ("NOTÍCIA", 20), ("TRABALHO", 16), ("CASA", 24),
    # Common verbs & connectors
    ("PODE", 26), ("CONSIGO", 24), ("SINTO", 26), ("SENTINDO", 24), ("TEM", 24),
    ("ESTÁ", 28), ("ESTAVA", 18), ("VAI", 22), ("VOU", 22), ("FAZER", 20),
    ("VER", 22), ("OUVIR", 22), ("FALAR", 24), ("DIZER", 22), ("SABER", 22),
    ("AJUDA", 34), ("AJUDAR", 24), ("ESPERA", 24), ("DEVAGAR", 22),
    ("RÁPIDO", 22), ("FORTE", 24), ("FRACA", 20), ("MELHOR", 26), ("PIOR", 24),
    ("BOM DIA", 22), ("BOA TARDE", 20), ("BOA NOITE", 22), ("OI", 20), ("OLÁ", 20),
    ("DESCULPA", 18), ("VALEU", 18), ("BEIJO", 22),
]


@dataclass
class PhraseCard:
    id: str
    label: str
    speak: str
    category: str
    accent: str = "#38bdf8"
    is_alert: bool = False
    opens_menu: str = ""


DEFAULT_CARDS: list[dict] = [
    # --- URGENTE / TRAQUEO ---
    {
        "id": "alert_help",
        "label": "CHAMAR\nAJUDA",
        "speak": "Por favor, preciso de ajuda agora!",
        "category": "urgente",
        "accent": "#ef4444",
        "is_alert": True,
    },
    {
        "id": "aspirar",
        "label": "ASPIRAR\nSECREÇÃO",
        "speak": "Preciso que aspirem a traqueostomia, por favor.",
        "category": "urgente",
        "accent": "#f97316",
    },
    {
        "id": "falta_ar",
        "label": "FALTA\nDE AR",
        "speak": "Estou com falta de ar, preciso de avaliação agora.",
        "category": "urgente",
        "accent": "#ef4444",
        "is_alert": True,
    },
    {
        "id": "dor_menu",
        "label": "ESTOU\nCOM DOR",
        "speak": "Estou sentindo dor.",
        "category": "urgente",
        "accent": "#f59e0b",
        "opens_menu": "dor",
    },
    {
        "id": "posicao",
        "label": "MUDAR\nPOSIÇÃO",
        "speak": "Preciso mudar de posição na cama, por favor.",
        "category": "urgente",
        "accent": "#38bdf8",
    },
    {
        "id": "boca_seca",
        "label": "BOCA SECA\n/ ÁGUA",
        "speak": "Minha boca está seca, pode umedecer os lábios ou a boca?",
        "category": "urgente",
        "accent": "#06b6d4",
    },
    {
        "id": "olhos_colirio",
        "label": "COLÍRIO /\nCOÇA ROSTO",
        "speak": "Meus olhos estão secos ou meu rosto está coçando, pode ajudar?",
        "category": "urgente",
        "accent": "#a855f7",
    },
    {
        "id": "frio_calor",
        "label": "FRIO OU\nCALOR",
        "speak": "Estou desconfortável com a temperatura.",
        "category": "urgente",
        "accent": "#60a5fa",
        "opens_menu": "temperatura",
    },
    # --- SUBMENU TEMPERATURA ---
    {
        "id": "temp_frio",
        "label": "ESTOU\nCOM FRIO",
        "speak": "Estou com frio, pode colocar mais cobertor?",
        "category": "temperatura",
        "accent": "#38bdf8",
    },
    {
        "id": "temp_calor",
        "label": "ESTOU\nCOM CALOR",
        "speak": "Estou com calor, pode descobrir um pouco ou refrescar?",
        "category": "temperatura",
        "accent": "#f97316",
    },
    # --- SUBMENU DOR ---
    {
        "id": "dor_geral",
        "label": "DOR FORTE\n(REMÉDIO)",
        "speak": "Estou com dor forte, preciso de medicação para dor.",
        "category": "dor",
        "accent": "#ef4444",
    },
    {
        "id": "dor_pescoco",
        "label": "PESCOÇO /\nTRAQUEO",
        "speak": "Está doendo ou incomodando no pescoço e na traqueostomia.",
        "category": "dor",
        "accent": "#f97316",
    },
    {
        "id": "dor_cabeca",
        "label": "DOR DE\nCABEÇA",
        "speak": "Estou com dor de cabeça.",
        "category": "dor",
        "accent": "#f59e0b",
    },
    {
        "id": "dor_costas",
        "label": "COSTAS /\nOMBRO",
        "speak": "Minhas costas ou ombros estão doendo, preciso ajeitar a posição.",
        "category": "dor",
        "accent": "#eab308",
    },
    {
        "id": "dor_pernas",
        "label": "PERNAS /\nPÉS",
        "speak": "Minhas pernas ou pés estão doendo ou formigando.",
        "category": "dor",
        "accent": "#a855f7",
    },
    {
        "id": "dor_bracos",
        "label": "BRAÇOS /\nACESSO",
        "speak": "Meu braço ou o acesso venoso está doendo.",
        "category": "dor",
        "accent": "#38bdf8",
    },
    {
        "id": "dor_peito",
        "label": "DOR NO\nPEITO",
        "speak": "Estou sentindo dor no peito, por favor chamem a equipe.",
        "category": "dor",
        "accent": "#ef4444",
        "is_alert": True,
    },
    {
        "id": "dor_barriga",
        "label": "BARRIGA /\nENJOO",
        "speak": "Estou com dor na barriga ou enjoo.",
        "category": "dor",
        "accent": "#10b981",
    },
    # --- CONVERSA & CONFORTO ---
    {
        "id": "conv_familia",
        "label": "QUERO VER\nFAMÍLIA",
        "speak": "Quero ver minha família ou falar com eles.",
        "category": "conversa",
        "accent": "#ec4899",
    },
    {
        "id": "conv_dormir",
        "label": "QUERO\nDESCANSAR",
        "speak": "Quero descansar e dormir um pouco.",
        "category": "conversa",
        "accent": "#818cf8",
    },
    {
        "id": "conv_luz_off",
        "label": "APAGAR\nA LUZ",
        "speak": "Pode apagar ou diminuir a luz, por favor?",
        "category": "conversa",
        "accent": "#64748b",
    },
    {
        "id": "conv_luz_on",
        "label": "ACENDER\nA LUZ",
        "speak": "Pode acender a luz, por favor?",
        "category": "conversa",
        "accent": "#fbbf24",
    },
    {
        "id": "conv_musica",
        "label": "MÚSICA /\nCELULAR",
        "speak": "Pode colocar música ou ler minhas mensagens no celular?",
        "category": "conversa",
        "accent": "#22c55e",
    },
    {
        "id": "conv_bem",
        "label": "ESTOU BEM,\nAGRADEÇO",
        "speak": "Estou bem agora, agradeço muito.",
        "category": "conversa",
        "accent": "#10b981",
    },
    {
        "id": "conv_ansiosa",
        "label": "MEDO /\nANSIEDADE",
        "speak": "Estou sentindo ansiedade ou medo, fica um pouco comigo.",
        "category": "conversa",
        "accent": "#c084fc",
    },
    {
        "id": "conv_horas",
        "label": "QUE HORAS\nSÃO?",
        "speak": "Que horas são? Me conta como está o dia lá fora.",
        "category": "conversa",
        "accent": "#38bdf8",
    },
]

PHRASE_PRESETS_META: list[dict[str, str]] = [
    {"id": "hospital_traqueo", "label": "UTI / Traqueostomia"},
    {"id": "hospital_geral", "label": "Hospital Geral"},
    {"id": "casa", "label": "Casa / Dia a Dia"},
]


def _build_hospital_general_cards() -> list[dict]:
    cards = [dict(c) for c in DEFAULT_CARDS]
    for c in cards:
        if c["id"] == "aspirar":
            c["label"] = "CHAMAR\nENFERMAGEM"
            c["speak"] = "Pode chamar a enfermagem, por favor?"
        elif c["id"] == "dor_pescoco":
            c["label"] = "PESCOÇO /\nGARGANTA"
            c["speak"] = "Está doendo ou incomodando no pescoço ou na garganta."
    return cards


def _build_home_cards() -> list[dict]:
    cards = [dict(c) for c in DEFAULT_CARDS]
    for c in cards:
        if c["id"] == "aspirar":
            c["label"] = "BANHEIRO /\nHIGIENE"
            c["speak"] = "Preciso de ajuda para ir ao banheiro ou fazer higiene."
        elif c["id"] == "falta_ar":
            c["label"] = "FOME /\nCOMER"
            c["speak"] = "Estou com fome ou vontade de comer alguma coisa."
            c["is_alert"] = False
            c["accent"] = "#f59e0b"
        elif c["id"] == "boca_seca":
            c["label"] = "SEDE /\nÁGUA"
            c["speak"] = "Estou com sede, pode me dar água, por favor?"
        elif c["id"] == "dor_pescoco":
            c["label"] = "PESCOÇO /\nGARGANTA"
            c["speak"] = "Está doendo ou incomodando no pescoço ou na garganta."
        elif c["id"] == "dor_bracos":
            c["label"] = "BRAÇOS /\nMÃOS"
            c["speak"] = "Meus braços ou mãos estão doendo ou incomodando."
        elif c["id"] == "conv_familia":
            c["label"] = "CONVERSAR\nCOMIGO"
            c["speak"] = "Quero conversar um pouco com você."
    return cards


PHRASE_PRESETS: dict[str, list[dict]] = {
    "hospital_traqueo": DEFAULT_CARDS,
    "hospital_geral": _build_hospital_general_cards(),
    "casa": _build_home_cards(),
}


class AlphabeticalHalvesKeyboard:
    """
    Predictable, low-cognitive-load alphabetical binary-split keyboard (multi-language):
      - Root Left:  [Top 2 predicted words] + Left half of language alphabet
      - Root Right: Right half of language alphabet
      - Picking Left or Right splits that side cleanly in half while keeping Words / Letters / Actions visually separated!
      - Looking UP at depth > 0 undoes 1 split; looking UP at root with text opens Speak/Delete/Home; empty returns to Home.
    """

    def __init__(
        self,
        learned_path: Path,
        alphabet_left: Optional[list[str]] = None,
        alphabet_right: Optional[list[str]] = None,
        base_words: Optional[list[tuple[str, float]]] = None,
        labels: Optional[dict[str, str]] = None,
    ):
        self.learned_path = learned_path
        self.alphabet_left: list[str] = list(alphabet_left) if alphabet_left else list(PT_ALPHABET_LEFT)
        self.alphabet_right: list[str] = list(alphabet_right) if alphabet_right else list(PT_ALPHABET_RIGHT)
        self.base_words: list[tuple[str, float]] = list(base_words) if base_words is not None else list(BASE_PT_WORDS)
        self.labels: dict[str, str] = {
            "space": "ESPAÇO",
            "speak_phrase": "FALAR FRASE",
            "backspace": "APAGAR LETRA",
            "home": "MENU INICIAL",
            "home_sub": "Mantém o texto salvo",
            "words_badge": "PALAVRAS",
            "actions_badge": "AÇÕES",
        }
        if labels:
            self.labels.update(labels)
        self.learned: dict[str, float] = {}
        self._load_learned()
        self.text: str = ""
        self._in_finish_menu: bool = False
        # Each stack frame is (left_items, right_items)
        self.stack: list[tuple[list[dict[str, Any]], list[dict[str, Any]]]] = []
        self.reset_to_root()

    def set_language_config(
        self,
        learned_path: Path,
        alphabet_left: list[str],
        alphabet_right: list[str],
        base_words: list[tuple[str, float]],
        labels: dict[str, str],
    ) -> None:
        self.learned_path = learned_path
        self.alphabet_left = list(alphabet_left) or list(PT_ALPHABET_LEFT)
        self.alphabet_right = list(alphabet_right) or list(PT_ALPHABET_RIGHT)
        self.base_words = list(base_words)
        self.labels.update(labels)
        self.learned = {}
        self._load_learned()
        self.reset_to_root()

    def _load_learned(self) -> None:
        if self.learned_path.exists():
            try:
                self.learned = json.loads(self.learned_path.read_text(encoding="utf-8"))
            except Exception:
                self.learned = {}

    def _save_learned(self) -> None:
        self.learned_path.parent.mkdir(parents=True, exist_ok=True)
        self.learned_path.write_text(json.dumps(self.learned, ensure_ascii=False, indent=2), encoding="utf-8")

    def remember_sentence(self, sentence: str) -> None:
        for raw in sentence.upper().split():
            w = raw.strip(".,!?;:")
            if len(w) >= 2:
                self.learned[w] = self.learned.get(w, 0.0) + 15.0
        self._save_learned()

    def _current_prefix(self) -> str:
        if not self.text or self.text.endswith(" "):
            return ""
        return self.text.split(" ")[-1].upper()

    def _predict_words(self, prefix: str, limit: int = 4) -> list[str]:
        pool: dict[str, float] = {w: sc for w, sc in self.base_words}
        for w, sc in self.learned.items():
            pool[w] = pool.get(w, 12.0) + sc

        if prefix:
            matches = [(w, sc) for w, sc in pool.items() if w.startswith(prefix) and w != prefix]
        else:
            matches = list(pool.items())
        matches.sort(key=lambda x: -x[1])
        return [w for w, _ in matches[:limit]]

    def _build_root_halves(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        prefix = self._current_prefix()
        left_words: list[dict[str, Any]] = []
        # Show predicted whole words ONLY when typing a word prefix (zero clutter before 1st letter!)
        if prefix:
            preds = self._predict_words(prefix, limit=2)
            left_words = [{"kind": "word", "label": w, "value": w, "accent": "#22c55e"} for w in preds]
            if len(left_words) < 2:
                left_words.append(
                    {"kind": "word", "label": self.labels["space"], "value": "__SPACE__", "accent": "#818cf8"}
                )

        left_letters = [{"kind": "letter", "label": ch, "value": ch, "accent": "#38bdf8"} for ch in self.alphabet_left]
        right_letters = [{"kind": "letter", "label": ch, "value": ch, "accent": "#38bdf8"} for ch in self.alphabet_right]

        left = left_words + left_letters
        right = right_letters
        return left, right

    @staticmethod
    def _split_cleanly(items: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Split chosen group cleanly in half while keeping Words / Letters / Actions tidy."""
        words = [x for x in items if x["kind"] == "word"]
        letters = [x for x in items if x["kind"] == "letter"]
        actions = [x for x in items if x["kind"] == "action"]

        if letters and words:
            return words, letters
        if letters and actions:
            return letters, actions

        mid = (len(items) + 1) // 2
        return items[:mid], items[mid:]

    def half_title(self, items: list[dict[str, Any]]) -> str:
        """Human-friendly instant range badge (e.g. 'A — L', 'M — Z', 'WORDS', 'ACTIONS')."""
        if len(items) == 1:
            return items[0]["label"]
        letters = [x["label"] for x in items if x["kind"] == "letter"]
        words = [x for x in items if x["kind"] == "word"]
        actions = [x for x in items if x["kind"] == "action"]
        parts = []
        if letters:
            parts.append(f"{letters[0]} — {letters[-1]}" if len(letters) > 1 else letters[0])
        if words:
            parts.append(self.labels["words_badge"])
        if actions:
            parts.append(self.labels["actions_badge"])
        return " · ".join(parts)

    def reset_to_root(self) -> None:
        self._in_finish_menu = False
        self.stack = [self._build_root_halves()]

    @property
    def depth(self) -> int:
        return max(0, len(self.stack) - 1)

    def get_halves(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        return self.stack[-1]

    def pick_side(self, side: str) -> tuple[str, str]:
        """Returns (event, payload): event in ('narrowed', 'typed', 'speak', 'backspace', 'home')."""
        left, right = self.stack[-1]
        chosen = left if side == "left" else right
        if not chosen:
            return "narrowed", ""
        if len(chosen) == 1:
            it = chosen[0]
            kind = it["kind"]
            val = it["value"]
            if kind == "action":
                if val == "__SPEAK__":
                    spoken = self.text.strip()
                    if spoken:
                        self.remember_sentence(spoken)
                    self.text = ""
                    self.reset_to_root()
                    return "speak", spoken
                elif val == "__BACKSPACE__":
                    # Strip trailing space first if cursor is right after a word, then erase 1 char
                    self.text = self.text.rstrip(" ")[:-1] if self.text.endswith(" ") and len(self.text.strip()) > 0 else self.text[:-1]
                    if self._in_finish_menu and self.text.strip():
                        # Stay right on the Finish Menu with updated sentence ready to SPEAK in 1 look!
                        self.reset_to_root()
                        self.open_finish_menu()
                    else:
                        self.reset_to_root()
                    return "backspace", self.text
                elif val == "__HOME__":
                    self.reset_to_root()
                    return "home", ""
                else:
                    self.text += val
                    self.reset_to_root()
                    return "typed", val
            elif kind == "word":
                if val == "__SPACE__":
                    self.text += " "
                else:
                    prefix = self._current_prefix()
                    if prefix:
                        self.text = self.text[: -len(prefix)] + val + " "
                    else:
                        self.text += val + " "
                self.reset_to_root()
                return "typed", val
            else:
                self.text += val
                self.reset_to_root()
                return "typed", val

        self.stack.append(self._split_cleanly(chosen))
        return "narrowed", ""

    def open_finish_menu(self) -> None:
        """Show giant 2-option screen: LEFT = SPEAK SENTENCE, RIGHT = BACKSPACE / HOME."""
        self._in_finish_menu = True
        spoken_preview = self.text.strip()
        left = [
            {
                "kind": "action",
                "label": self.labels["speak_phrase"],
                "subtitle": f"“{spoken_preview}”",
                "value": "__SPEAK__",
                "accent": "#22c55e",
            }
        ]
        right = [
            {"kind": "action", "label": self.labels["backspace"], "value": "__BACKSPACE__", "accent": "#f59e0b"},
            {
                "kind": "action",
                "label": self.labels["home"],
                "subtitle": self.labels["home_sub"],
                "value": "__HOME__",
                "accent": "#64748b",
            },
        ]
        self.stack.append((left, right))

    def undo(self) -> str:
        """Go back 1 split; at root with text -> open Speak/Home choice; at root empty -> Home."""
        if len(self.stack) > 1:
            self.stack.pop()
            if len(self.stack) == 1:
                self._in_finish_menu = False
            return "step_back"
        if self.text.strip():
            self.open_finish_menu()
            return "finish_menu"
        return "exit_keyboard"

    def clear_all(self) -> None:
        self.text = ""
        self.reset_to_root()


class PhrasesStore:
    """Loads/saves hospital & caregiver-customized phrase cards with preset, edit, and backup support."""

    def __init__(
        self,
        path: Path,
        presets: Optional[dict[str, list[dict]]] = None,
        default_preset: str = "hospital_traqueo",
        base_speakables: Optional[list[str]] = None,
    ):
        self.path = path
        self._presets: dict[str, list[dict]] = presets if presets else PHRASE_PRESETS
        self._default_preset: str = default_preset
        self._base_speakables: list[str] = (
            list(base_speakables) if base_speakables else ["Sim", "Não", "Por favor, preciso de ajuda agora!"]
        )
        self.cards: list[PhraseCard] = []
        self.load()

    def set_language_config(
        self,
        path: Path,
        presets: dict[str, list[dict]],
        default_preset: str = "hospital_traqueo",
        base_speakables: Optional[list[str]] = None,
    ) -> None:
        self.path = path
        self._presets = presets if presets else PHRASE_PRESETS
        self._default_preset = default_preset
        if base_speakables:
            self._base_speakables = list(base_speakables)
        self.load()

    @staticmethod
    def _cards_from_raw(raw: list[dict]) -> list[PhraseCard]:
        out: list[PhraseCard] = []
        for idx, c in enumerate(raw):
            if not isinstance(c, dict):
                continue
            label = str(c.get("label", "")).strip()
            speak = str(c.get("speak", "")).strip()
            category = str(c.get("category", "conversa")).strip() or "conversa"
            if not label or not speak:
                continue
            cid = str(c.get("id") or f"card_{idx + 1}").strip()
            out.append(
                PhraseCard(
                    id=cid,
                    label=label,
                    speak=speak,
                    category=category,
                    accent=str(c.get("accent", "#38bdf8")),
                    is_alert=bool(c.get("is_alert", False)),
                    opens_menu=str(c.get("opens_menu", "")),
                )
            )
        return out

    def load(self) -> None:
        raw = self._presets.get(self._default_preset) or next(iter(self._presets.values()), DEFAULT_CARDS)
        if self.path.exists():
            try:
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(loaded, list) and loaded:
                    raw = loaded
            except Exception:
                pass
        self.cards = self._cards_from_raw(raw)
        if not self.path.exists():
            self.save()

    def _serialize(self) -> list[dict[str, Any]]:
        return [
            {
                "id": c.id,
                "label": c.label,
                "speak": c.speak,
                "category": c.category,
                "accent": c.accent,
                "is_alert": c.is_alert,
                "opens_menu": c.opens_menu,
            }
            for c in self.cards
        ]

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self._serialize(), ensure_ascii=False, indent=2), encoding="utf-8")

    def by_category(self, category: str) -> list[PhraseCard]:
        return [c for c in self.cards if c.category == category]

    def to_dicts(self, category: str = "") -> list[dict[str, Any]]:
        src = self.by_category(category) if category else self.cards
        return [
            {
                "id": c.id,
                "label": c.label,
                "label_flat": c.label.replace("\n", " "),
                "speak": c.speak,
                "category": c.category,
                "accent": c.accent,
                "is_alert": c.is_alert,
                "opens_menu": c.opens_menu,
            }
            for c in src
        ]

    def add_custom_phrase(self, label: str, speak: str, category: str = "conversa") -> Optional[PhraseCard]:
        clean_label = label.strip().upper()[:26]
        clean_speak = speak.strip()
        if not clean_label or not clean_speak:
            return None
        cid = f"custom_{int(time.time() * 1000)}_{len(self.cards) + 1}"
        card = PhraseCard(id=cid, label=clean_label, speak=clean_speak, category=category, accent="#38bdf8")
        self.cards.append(card)
        self.save()
        return card

    def update_phrase(self, card_id: str, label: str, speak: str, category: Optional[str] = None) -> bool:
        clean_label = label.strip().upper()[:26]
        clean_speak = speak.strip()
        if not clean_label or not clean_speak:
            return False
        for c in self.cards:
            if c.id == card_id:
                c.label = clean_label
                c.speak = clean_speak
                if category:
                    c.category = category
                self.save()
                return True
        return False

    def delete_phrase(self, card_id: str) -> bool:
        before = len(self.cards)
        self.cards = [c for c in self.cards if c.id != card_id]
        if len(self.cards) != before:
            self.save()
            return True
        return False

    def apply_preset(self, preset_id: str) -> bool:
        raw = self._presets.get(preset_id)
        if not raw:
            return False
        self.cards = self._cards_from_raw(raw)
        self.save()
        return True

    def export_to_json(self, dest_path: Path) -> Path:
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        dest_path.write_text(json.dumps(self._serialize(), ensure_ascii=False, indent=2), encoding="utf-8")
        return dest_path

    def import_from_json(self, src_path: Path, merge: bool = False) -> int:
        loaded = json.loads(src_path.read_text(encoding="utf-8"))
        if not isinstance(loaded, list):
            raise ValueError("Expected a JSON list of phrase cards")
        parsed = self._cards_from_raw(loaded)
        if not parsed:
            raise ValueError("No valid phrase cards found in file")
        if merge:
            existing_ids = {c.id for c in self.cards}
            added = 0
            for card in parsed:
                if card.id in existing_ids:
                    for i, cur in enumerate(self.cards):
                        if cur.id == card.id:
                            self.cards[i] = card
                            break
                else:
                    self.cards.append(card)
                    existing_ids.add(card.id)
                added += 1
            self.save()
            return added
        self.cards = parsed
        self.save()
        return len(parsed)

    def all_speakable_texts(self) -> list[str]:
        base = list(self._base_speakables)
        for c in self.cards:
            if c.speak and c.speak not in base:
                base.append(c.speak)
        return base
