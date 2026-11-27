"""Gestionnaire MIDI natif (mido + python-rtmidi) avec presets, persistance JSON et MIDI Learn."""

from __future__ import annotations

import copy
import json
import time
from pathlib import Path
from typing import Dict, List, Optional

from PySide6.QtCore import QObject, QTimer, Signal

try:
    import mido
except Exception:  # pragma: no cover - repli si mido indisponible
    mido = None


CONFIG_PATH = Path.home() / ".boombap_orbit_midi.json"

MIDI_PRESETS: Dict[str, Dict[str, List[int]]] = {
    "gm": {
        "kick": [36, 35],
        "snare": [38, 40, 37],
        "hihat": [42, 44],
        "openhh": [46, 49],
    },
    "roland": {
        "kick": [36],
        "snare": [38, 40, 37],
        "hihat": [42, 22, 44],
        "openhh": [46, 26, 49, 55],
    },
    "alesis": {
        "kick": [36],
        "snare": [38, 40],
        "hihat": [42, 44, 21],
        "openhh": [46, 23, 49],
    },
}


class MidiManager(QObject):
    """Écoute les ports MIDI entrants et émet des signaux thread-safe vers l'UI Qt."""

    drum_hit = Signal(str, float, float)  # lane_id, velocity (0..1), timestamp_ms
    status_changed = Signal(str, str, list)  # state ('connected'|'warning'|'error'), text, port_names
    raw_midi = Signal(int, int, str, list)  # note, velocity, device_name, matched_lanes
    learn_captured = Signal(str, int)  # lane_id, note

    # Signal interne pour transférer les messages reçus sur le thread rtmidi vers le thread Qt
    _message_received = Signal(str, int, int, float)

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.selected_input: str = "all"
        self.learning_lane_id: Optional[str] = None
        self.debounce_ms: float = 28.0
        self._last_lane_trigger_ms: Dict[str, float] = {}

        self.mapping: Dict[str, List[int]] = self._load_mapping()
        self._open_ports: Dict[str, object] = {}
        self._known_port_names: List[str] = []
        self._midi_available = False

        self._message_received.connect(self._process_midi_message)

        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(1500)
        self._poll_timer.timeout.connect(self.refresh_inputs)

    def _load_mapping(self) -> Dict[str, List[int]]:
        try:
            if CONFIG_PATH.exists():
                raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
                if (
                    isinstance(raw, dict)
                    and isinstance(raw.get("kick"), list)
                    and isinstance(raw.get("snare"), list)
                ):
                    return {
                        k: [int(n) for n in v]
                        for k, v in raw.items()
                        if isinstance(v, list)
                    }
        except Exception:
            pass
        return copy.deepcopy(MIDI_PRESETS["gm"])

    def _save_mapping(self) -> None:
        try:
            CONFIG_PATH.write_text(
                json.dumps(self.mapping, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except Exception:
            pass

    def apply_preset(self, preset_key: str) -> None:
        preset = MIDI_PRESETS.get(preset_key)
        if not preset:
            return
        self.mapping = copy.deepcopy(preset)
        self._save_mapping()

    def add_note_to_lane(self, lane_id: str, note: int) -> None:
        for key in list(self.mapping.keys()):
            self.mapping[key] = [n for n in self.mapping[key] if n != note]
        self.mapping.setdefault(lane_id, [])
        self.mapping[lane_id].append(note)
        self.mapping[lane_id].sort()
        self._save_mapping()

    def remove_note_from_lane(self, lane_id: str, note: int) -> None:
        if lane_id not in self.mapping:
            return
        self.mapping[lane_id] = [n for n in self.mapping[lane_id] if n != note]
        self._save_mapping()

    def start_learn(self, lane_id: str) -> None:
        self.learning_lane_id = lane_id

    def stop_learn(self) -> None:
        self.learning_lane_id = None

    def set_selected_input(self, input_name: str) -> None:
        self.selected_input = input_name or "all"

    def init(self) -> None:
        """Initialise le backend MIDI et ouvre les ports disponibles."""
        if mido is None:
            self._midi_available = False
            self.status_changed.emit(
                "error",
                "Module mido/rtmidi indisponible (Mode clavier actif : Espace / F / J / K)",
                [],
            )
            return

        try:
            mido.get_input_names()
            self._midi_available = True
        except Exception as exc:
            self._midi_available = False
            self.status_changed.emit(
                "error",
                f"Backend MIDI indisponible : {exc}",
                [],
            )
            return

        self.refresh_inputs(force_emit=True)
        self._poll_timer.start()

    def close(self) -> None:
        """Ferme tous les ports MIDI ouverts."""
        self._poll_timer.stop()
        for port in list(self._open_ports.values()):
            try:
                port.close()
            except Exception:
                pass
        self._open_ports.clear()

    def refresh_inputs(self, force_emit: bool = False) -> None:
        """Détecte le branchement / débranchement à chaud des contrôleurs MIDI."""
        if not self._midi_available or mido is None:
            return

        try:
            port_names = list(mido.get_input_names())
        except Exception as exc:
            self.status_changed.emit("error", f"Erreur scan MIDI : {exc}", [])
            return

        if not force_emit and port_names == self._known_port_names:
            return

        self._known_port_names = port_names

        # Fermer les ports disparus
        for name in list(self._open_ports.keys()):
            if name not in port_names:
                try:
                    self._open_ports[name].close()
                except Exception:
                    pass
                del self._open_ports[name]

        # Ouvrir les nouveaux ports
        for name in port_names:
            if name not in self._open_ports:
                try:
                    port = mido.open_input(
                        name,
                        callback=lambda msg, dev=name: self._on_rtmidi_callback(dev, msg),
                    )
                    self._open_ports[name] = port
                except Exception:
                    pass

        if not port_names:
            self.status_changed.emit(
                "warning",
                "Aucune batterie MIDI détectée (Mode clavier actif : Espace / F / J / K)",
                [],
            )
        else:
            joined = ", ".join(port_names)
            self.status_changed.emit(
                "connected",
                f"MIDI connecté : {joined}",
                port_names,
            )

    def _on_rtmidi_callback(self, device_name: str, msg) -> None:
        """Appelé sur le thread rtmidi : capture le timestamp exact et relaye vers Qt."""
        if getattr(msg, "type", None) != "note_on":
            return
        velocity = int(getattr(msg, "velocity", 0))
        if velocity <= 0:
            return
        note = int(getattr(msg, "note", 0))
        now_ms = time.perf_counter() * 1000.0
        self._message_received.emit(device_name, note, velocity, now_ms)

    def _process_midi_message(
        self, device_name: str, note: int, velocity: int, now_ms: float
    ) -> None:
        if self.selected_input != "all" and device_name != self.selected_input:
            return

        matched_lanes = self._find_lanes_for_note(note)
        self.raw_midi.emit(note, velocity, device_name, matched_lanes)

        if self.learning_lane_id:
            target_lane = self.learning_lane_id
            self.add_note_to_lane(target_lane, note)
            self.learning_lane_id = None
            self.learn_captured.emit(target_lane, note)
            return

        if not matched_lanes:
            return

        for lane_id in matched_lanes:
            last_ms = self._last_lane_trigger_ms.get(lane_id, 0.0)
            if now_ms - last_ms < self.debounce_ms:
                continue
            self._last_lane_trigger_ms[lane_id] = now_ms
            self.drum_hit.emit(lane_id, velocity / 127.0, now_ms)

    def _find_lanes_for_note(self, note: int) -> List[str]:
        return [
            lane_id
            for lane_id, notes in self.mapping.items()
            if isinstance(notes, list) and note in notes
        ]
