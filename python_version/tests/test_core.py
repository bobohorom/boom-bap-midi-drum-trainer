"""Tests unitaires sans GUI (patterns, audio, midi) — peuvent s'exécuter dans le sandbox."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import numpy as np

from boombap_orbit.audio import BoomBapAudio
from boombap_orbit.midi import MIDI_PRESETS, MidiManager
from boombap_orbit.patterns import (
    BOOM_BAP_PATTERNS,
    DRUM_LANES,
    PatternEvent,
    build_pattern_events,
    get_swung_step_phase,
)


class TestPatterns(unittest.TestCase):
    def test_lane_order(self) -> None:
        ids = [l.id for l in DRUM_LANES]
        self.assertEqual(ids, ["kick", "snare", "hihat", "openhh"])

    def test_swing_phase_straight(self) -> None:
        # Pas pairs : phase exactement sur la double croche binaire
        for step in range(0, 16, 2):
            phase = get_swung_step_phase(step, 50)
            expected = step / 16
            self.assertAlmostEqual(phase, expected, places=9, msg=f"step={step}")

    def test_swing_phase_odd_increases_with_swing(self) -> None:
        p50 = get_swung_step_phase(1, 50)
        p56 = get_swung_step_phase(1, 56)
        p64 = get_swung_step_phase(1, 64)
        self.assertLess(p50, p56)
        self.assertLess(p56, p64)

    def test_swing_phase_in_range(self) -> None:
        for swing in (50, 54, 56, 60, 64):
            for step in range(16):
                phase = get_swung_step_phase(step, swing)
                self.assertGreaterEqual(phase, 0.0)
                self.assertLess(phase, 1.0)

    def test_all_patterns_have_steps(self) -> None:
        self.assertEqual(len(BOOM_BAP_PATTERNS), 5)
        for pat in BOOM_BAP_PATTERNS:
            self.assertIn("kick", pat.steps)
            self.assertIn("snare", pat.steps)
            self.assertIn("hihat", pat.steps)
            self.assertIn("openhh", pat.steps)

    def test_build_pattern_events_sorted(self) -> None:
        for pat in BOOM_BAP_PATTERNS:
            events = build_pattern_events(pat, pat.default_swing)
            self.assertGreater(len(events), 0, f"Pattern {pat.id} has no events")
            phases = [e.phase for e in events]
            self.assertEqual(phases, sorted(phases), f"Events not sorted for {pat.id}")

    def test_build_pattern_events_all_lanes(self) -> None:
        pat = BOOM_BAP_PATTERNS[0]  # Boom Bap Classique
        events = build_pattern_events(pat, 56)
        lane_ids = {e.lane_id for e in events}
        self.assertIn("kick", lane_ids)
        self.assertIn("snare", lane_ids)
        self.assertIn("hihat", lane_ids)

    def test_step_count_matches_pattern(self) -> None:
        for pat in BOOM_BAP_PATTERNS:
            events = build_pattern_events(pat, pat.default_swing)
            total_steps = sum(len(v) for v in pat.steps.values())
            self.assertEqual(len(events), total_steps, f"Mismatch for {pat.id}")


class TestAudioSynthesis(unittest.TestCase):
    def setUp(self) -> None:
        self.audio = BoomBapAudio()

    def _assert_valid_audio(self, buf: "np.ndarray", name: str) -> None:
        self.assertIsInstance(buf, np.ndarray, f"{name} not ndarray")
        self.assertGreater(len(buf), 100, f"{name} too short")
        self.assertTrue(np.all(np.isfinite(buf)), f"{name} has NaN/Inf")
        self.assertLessEqual(float(np.max(np.abs(buf))), 1.0 + 1e-6, f"{name} clips")
        self.assertEqual(buf.dtype, np.float32, f"{name} wrong dtype")

    def test_kick(self) -> None:
        self._assert_valid_audio(self.audio._drum_cache["kick"], "kick")

    def test_snare(self) -> None:
        self._assert_valid_audio(self.audio._drum_cache["snare"], "snare")

    def test_hihat_closed(self) -> None:
        self._assert_valid_audio(self.audio._drum_cache["hihat"], "hihat")

    def test_hihat_open(self) -> None:
        buf = self.audio._drum_cache["openhh"]
        self._assert_valid_audio(buf, "openhh")
        # Le open HH doit être plus long que le fermé
        self.assertGreater(len(buf), len(self.audio._drum_cache["hihat"]))

    def test_metro_downbeat(self) -> None:
        self._assert_valid_audio(self.audio._drum_cache["metro_down"], "metro_down")

    def test_metro_upbeat(self) -> None:
        self._assert_valid_audio(self.audio._drum_cache["metro_up"], "metro_up")

    def test_backing_chord(self) -> None:
        buf = self.audio._synth_rhodes_chord([233.08, 293.66, 349.23, 466.16], 60.0 / 90.0)
        self._assert_valid_audio(buf, "backing_chord")

    def test_backing_bass(self) -> None:
        buf = self.audio._synth_bass_note(65.41, 0.8)
        self._assert_valid_audio(buf, "backing_bass")

    def test_play_drum_no_crash_without_stream(self) -> None:
        # Sans sounddevice démarré, play_drum ne doit pas crasher
        self.audio.play_drum("kick", velocity=0.9)
        self.audio.play_drum("snare", velocity=1.0, force=True)
        self.audio.play_metronome_click(is_downbeat=True)
        self.audio.play_backing_step(0, 0, 90)
        self.audio.play_backing_step(1, 2, 90)

    def test_soft_clip_bounded(self) -> None:
        x = np.linspace(-2.0, 2.0, 1000, dtype=np.float32)
        clipped = self.audio._soft_clip_curve(x)
        self.assertTrue(np.all(np.isfinite(clipped)))


class TestMidiManager(unittest.TestCase):
    def setUp(self) -> None:
        self.mgr = MidiManager()

    def test_default_preset_gm(self) -> None:
        # Si pas de fichier JSON existant, doit fallback sur GM
        expected_kick = sorted(MIDI_PRESETS["gm"]["kick"])
        self.assertEqual(sorted(self.mgr.mapping.get("kick", [])), expected_kick)

    def test_apply_preset_roland(self) -> None:
        self.mgr.apply_preset("roland")
        self.assertEqual(
            self.mgr.mapping["kick"], MIDI_PRESETS["roland"]["kick"]
        )
        self.assertEqual(
            sorted(self.mgr.mapping["hihat"]), sorted(MIDI_PRESETS["roland"]["hihat"])
        )

    def test_apply_preset_alesis(self) -> None:
        self.mgr.apply_preset("alesis")
        self.assertEqual(self.mgr.mapping["kick"], MIDI_PRESETS["alesis"]["kick"])

    def test_add_note_no_duplicate_across_lanes(self) -> None:
        self.mgr.apply_preset("gm")
        # Note 36 est dans kick. L'ajouter à snare doit la retirer de kick.
        self.mgr.add_note_to_lane("snare", 36)
        self.assertNotIn(36, self.mgr.mapping["kick"])
        self.assertIn(36, self.mgr.mapping["snare"])

    def test_add_note_sorted(self) -> None:
        self.mgr.apply_preset("gm")
        self.mgr.add_note_to_lane("kick", 10)
        self.assertEqual(self.mgr.mapping["kick"], sorted(self.mgr.mapping["kick"]))

    def test_remove_note(self) -> None:
        self.mgr.apply_preset("gm")
        self.mgr.add_note_to_lane("kick", 99)
        self.assertIn(99, self.mgr.mapping["kick"])
        self.mgr.remove_note_from_lane("kick", 99)
        self.assertNotIn(99, self.mgr.mapping["kick"])

    def test_remove_nonexistent_note_safe(self) -> None:
        self.mgr.apply_preset("gm")
        # Ne doit pas lever d'exception
        self.mgr.remove_note_from_lane("kick", 999)
        self.mgr.remove_note_from_lane("nonexistent", 36)

    def test_learn_mode(self) -> None:
        self.mgr.start_learn("snare")
        self.assertEqual(self.mgr.learning_lane_id, "snare")
        self.mgr.stop_learn()
        self.assertIsNone(self.mgr.learning_lane_id)

    def test_find_lanes_for_note(self) -> None:
        self.mgr.apply_preset("gm")
        lanes = self.mgr._find_lanes_for_note(36)
        self.assertIn("kick", lanes)

    def test_set_selected_input(self) -> None:
        self.mgr.set_selected_input("My MIDI Device")
        self.assertEqual(self.mgr.selected_input, "My MIDI Device")
        self.mgr.set_selected_input("")
        self.assertEqual(self.mgr.selected_input, "all")

    def test_timing_constants(self) -> None:
        # Vérification que les constantes critiques sont préservées
        from boombap_orbit.main_window import TIMING_WINDOWS
        self.assertEqual(TIMING_WINDOWS["PERFECT"], 35.0)
        self.assertEqual(TIMING_WINDOWS["GREAT"], 75.0)
        self.assertEqual(TIMING_WINDOWS["OK"], 115.0)

    def test_swing_physics(self) -> None:
        # get_swung_step_phase(0, swing) == 0.0 pour tout swing
        for sw in (50, 54, 56, 60, 64):
            self.assertAlmostEqual(get_swung_step_phase(0, sw), 0.0, places=9)

        # Le swing est limité entre 50 et 66
        p_clamped = get_swung_step_phase(1, 10)
        p_50 = get_swung_step_phase(1, 50)
        self.assertAlmostEqual(p_clamped, p_50, places=9)


if __name__ == "__main__":
    unittest.main(verbosity=2)
