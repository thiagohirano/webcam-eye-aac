from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.aac_logic import PHRASE_PRESETS, AlphabeticalHalvesKeyboard, PhrasesStore


class TestAlphabeticalHalvesKeyboard(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.learned_path = Path(self._tmp.name) / "learned_words.json"
        self.kb = AlphabeticalHalvesKeyboard(self.learned_path)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_root_has_no_words_before_first_letter(self) -> None:
        left, right = self.kb.get_halves()
        self.assertTrue(all(x["kind"] == "letter" for x in left))
        self.assertTrue(all(x["kind"] == "letter" for x in right))
        self.assertEqual(left[0]["label"], "A")
        self.assertEqual(right[-1]["label"], "Ç")

    def test_binary_split_types_letter_and_shows_predictions(self) -> None:
        # Drill down to 'A' by repeatedly picking left
        event = ""
        payload = ""
        for _ in range(10):
            event, payload = self.kb.pick_side("left")
            if event == "typed":
                break
        self.assertEqual(event, "typed")
        self.assertEqual(payload, "A")
        self.assertEqual(self.kb.text, "A")

        # After typing a prefix, predicted words appear on the left half
        left, _ = self.kb.get_halves()
        self.assertTrue(any(x["kind"] == "word" for x in left))

    def test_undo_at_root_with_text_opens_finish_menu_and_speaks(self) -> None:
        self.kb.text = "OI"
        self.kb.reset_to_root()
        res = self.kb.undo()
        self.assertEqual(res, "finish_menu")

        # Left side in finish menu is single action: FALAR FRASE
        event, spoken = self.kb.pick_side("left")
        self.assertEqual(event, "speak")
        self.assertEqual(spoken, "OI")
        self.assertEqual(self.kb.text, "")
        self.assertIn("OI", self.kb.learned)

    def test_undo_at_root_empty_exits_keyboard(self) -> None:
        self.assertEqual(self.kb.undo(), "exit_keyboard")

    def test_backspace_in_finish_menu(self) -> None:
        self.kb.text = "DOR"
        self.kb.reset_to_root()
        self.kb.undo()  # opens finish menu
        self.kb.pick_side("right")  # splits [APAGAR LETRA, MENU INICIAL]
        event, remaining = self.kb.pick_side("left")  # APAGAR LETRA
        self.assertEqual(event, "backspace")
        self.assertEqual(remaining, "DO")


class TestPhrasesStore(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.phrases_path = Path(self._tmp.name) / "phrases.json"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_loads_defaults_and_persists(self) -> None:
        store = PhrasesStore(self.phrases_path)
        self.assertTrue(self.phrases_path.exists())
        self.assertGreater(len(store.by_category("urgente")), 0)
        self.assertGreater(len(store.by_category("conversa")), 0)

    def test_add_and_delete_custom_phrase(self) -> None:
        store = PhrasesStore(self.phrases_path)
        initial = len(store.cards)
        store.add_custom_phrase("chamar família", "Pode chamar minha família?", "conversa")
        self.assertEqual(len(store.cards), initial + 1)
        added = store.cards[-1]
        self.assertEqual(added.label, "CHAMAR FAMÍLIA")

        reloaded = PhrasesStore(self.phrases_path)
        self.assertEqual(len(reloaded.cards), initial + 1)

        reloaded.delete_phrase(added.id)
        self.assertEqual(len(reloaded.cards), initial)

    def test_apply_all_presets(self) -> None:
        store = PhrasesStore(self.phrases_path)
        for preset_id in PHRASE_PRESETS:
            self.assertTrue(store.apply_preset(preset_id))
            self.assertGreater(len(store.by_category("urgente")), 0)
            self.assertGreater(len(store.all_speakable_texts()), 5)
        self.assertFalse(store.apply_preset("nonexistent_preset"))


if __name__ == "__main__":
    unittest.main()
