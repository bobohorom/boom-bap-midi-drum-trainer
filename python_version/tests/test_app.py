"""Tests unitaires et smoke-test GUI hors-écran pour BOOM BAP ORBIT (PySide6)."""

from __future__ import annotations

import os
import sys
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import numpy as np
from PySide6.QtWidgets import QApplication

from boombap_orbit.audio import BoomBapAudio
from boombap_orbit.main_window import BoomBapWindow, TIMING_WINDOWS
from boombap_orbit.midi import MIDI_PRESETS, MidiManager
from boombap_orbit.midi_modal import MidiConfigDialog
from boombap_orbit.patterns import (
    BOOM_BAP_PATTERNS,
    DRUM_LANES,
    build_pattern_events,
    get_swung_step_phase,
)


class TestPatterns(unittest.TestCase):
    def test_swing_phases(self) -> None:
        self.assertEqual(get_swung_step_phase(0, 56), 0.0)
        self.assertAlmostEqual(get_swung_step_phase(1, 50), 1 / 16)
        self.assertGreater(get_swung_step_phase(1, 60), get_swung_step_phase(1, 50))
        self.assertAlmostEqual(get_swung_step_phase(4, 60), 0.25)

    def test_build_pattern_events_sorted(self) -> None:
        for pat in BOOM_BAP_PATTERNS:
            events = build_pattern_events(pat, pat.default_swing)
            self.assertGreater(len(events), 0)
            phases = [e.phase for e in events]
            self.assertEqual(phases, sorted(phases))


class TestAudioSynthesis(unittest.TestCase):
    def test_synth_buffers_valid(self) -> None:
        audio = BoomBapAudio()
        for key in ("kick", "snare", "hihat", "openhh", "metro_down", "metro_up"):
            buf = audio._drum_cache[key]
            self.assertGreater(len(buf), 100)
            self.assertTrue(np.all(np.isfinite(buf)))
            self.assertLessEqual(float(np.max(np.abs(buf))), 1.0)

        chord = audio._synth_rhodes_chord([233.08, 293.66, 349.23, 466.16], 60.0 / 90.0)
        bass = audio._synth_bass_note(65.41, 0.8)
        self.assertTrue(np.all(np.isfinite(chord)))
        self.assertTrue(np.all(np.isfinite(bass)))


class TestMidiManager(unittest.TestCase):
    def test_presets_and_mapping(self) -> None:
        mgr = MidiManager()
        mgr.apply_preset("roland")
        self.assertEqual(mgr.mapping["kick"], MIDI_PRESETS["roland"]["kick"])
        mgr.add_note_to_lane("snare", 99)
        self.assertIn(99, mgr.mapping["snare"])
        mgr.add_note_to_lane("kick", 99)
        self.assertNotIn(99, mgr.mapping["snare"])
        self.assertIn(99, mgr.mapping["kick"])
        mgr.remove_note_from_lane("kick", 99)
        self.assertNotIn(99, mgr.mapping["kick"])


class TestQtWindowSmoke(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_window_lifecycle_and_game_logic(self) -> None:
        win = BoomBapWindow()
        win.show()
        self.app.processEvents()

        # Vérifier le rendu du canvas circulaire
        pixmap = win.orbit_widget.grab()
        self.assertFalse(pixmap.isNull())
        self.assertGreater(pixmap.width(), 100)

        # Démarrer le jeu sans count-in pour tester le matching sur targetTimeMs absolu
        win.count_in_enabled = False
        win.start_game()
        self.assertTrue(win.is_playing)

        # Trouver la première note kick générée et simuler une frappe EXACTEMENT à target_time_ms
        kick_inst = next(
            inst
            for inst in win.note_instances.values()
            if inst.lane_id == "kick" and inst.bar_index == 0
        )
        win.handle_drum_hit("kick", 0.95, kick_inst.target_time_ms)
        self.assertEqual(kick_inst.status, "hit")
        self.assertEqual(win.stats.perfect, 1)
        self.assertEqual(win.stats.combo, 1)
        self.assertEqual(win.stats.score, 100)

        # Tester le changement de BPM à chaud (horloge continue)
        pending_snare = next(
            inst
            for inst in win.note_instances.values()
            if inst.lane_id == "snare" and inst.status == "pending"
        )
        old_target = pending_snare.target_time_ms
        win._set_bpm(110)
        self.assertEqual(win.bpm, 110)
        self.assertNotEqual(pending_snare.target_time_ms, old_target)

        # Tester une boucle de rendu + effet visuel
        win._loop()
        self.app.processEvents()
        pixmap2 = win.orbit_widget.grab()
        self.assertFalse(pixmap2.isNull())

        # Tester la modale MIDI
        dlg = MidiConfigDialog(win.midi, win)
        dlg.refresh_rows()
        dlg.close()

        win.stop_game(reset_stats=True)
        self.assertFalse(win.is_playing)
        self.assertEqual(win.stats.score, 0)
        self.assertEqual(len(DRUM_LANES), 4)
        self.assertEqual(TIMING_WINDOWS["PERFECT"], 35.0)
        win.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
