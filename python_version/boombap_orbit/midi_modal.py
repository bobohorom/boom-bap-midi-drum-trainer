"""Fenêtre de configuration des pads MIDI (presets & MIDI Learn)."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .midi import MidiManager
from .patterns import DRUM_LANES, LANE_BY_ID


class MidiConfigDialog(QDialog):
    """Boîte de dialogue modale pour configurer le mapping MIDI des 4 cercles."""

    mapping_updated = Signal()

    def __init__(self, midi: MidiManager, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.midi = midi
        self.setWindowTitle("Configuration des Pads MIDI")
        self.setModal(True)
        self.setMinimumWidth(560)
        self.setObjectName("MidiConfigDialog")

        self._build_ui()
        self.midi.learn_captured.connect(self._on_learn_captured)
        self.refresh_rows()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setSpacing(12)
        root.setContentsMargins(18, 18, 18, 18)

        title = QLabel("Configuration des Pads MIDI")
        title.setObjectName("ModalTitle")
        root.addWidget(title)

        desc = QLabel(
            "Cliquez sur Apprendre puis frappez le pad correspondant sur votre batterie électronique. "
            "Vous pouvez associer plusieurs notes (ex. caisse claire + rimshot) à un même cercle."
        )
        desc.setWordWrap(True)
        desc.setObjectName("MutedDesc")
        root.addWidget(desc)

        preset_row = QHBoxLayout()
        preset_row.setSpacing(8)
        preset_lbl = QLabel("Préréglages rapides :")
        preset_lbl.setObjectName("MutedDesc")
        preset_row.addWidget(preset_lbl)

        for key, label in (
            ("gm", "General MIDI / Standard"),
            ("roland", "Roland V-Drums"),
            ("alesis", "Alesis Nitro / Surge"),
        ):
            btn = QPushButton(label)
            btn.setObjectName("SecondaryButton")
            btn.clicked.connect(lambda _=False, k=key, lbl=label: self._apply_preset(k, lbl))
            preset_row.addWidget(btn)

        preset_row.addStretch(1)
        root.addLayout(preset_row)

        self._rows_container = QVBoxLayout()
        self._rows_container.setSpacing(8)
        root.addLayout(self._rows_container)

        footer = QHBoxLayout()
        self._status_label = QLabel("Prêt. Cliquez sur « Apprendre » puis frappez un pad.")
        self._status_label.setObjectName("MutedSmall")
        footer.addWidget(self._status_label, 1)

        btn_done = QPushButton("Terminer")
        btn_done.setObjectName("PrimaryButton")
        btn_done.clicked.connect(self.accept)
        footer.addWidget(btn_done)
        root.addLayout(footer)

    def _apply_preset(self, preset_key: str, label: str) -> None:
        self.midi.apply_preset(preset_key)
        self.midi.stop_learn()
        self.refresh_rows()
        self.mapping_updated.emit()
        self._status_label.setText(f"Préréglage « {label} » appliqué.")

    def _on_learn_captured(self, lane_id: str, note: int) -> None:
        lane = LANE_BY_ID.get(lane_id)
        name = lane.name if lane else lane_id
        self._status_label.setText(f"Note MIDI #{note} assignée à « {name} » !")
        self.refresh_rows()
        self.mapping_updated.emit()

    def _clear_layout(self, layout: QVBoxLayout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def refresh_rows(self) -> None:
        self._clear_layout(self._rows_container)

        for lane in DRUM_LANES:
            notes = self.midi.mapping.get(lane.id, [])
            is_learning = self.midi.learning_lane_id == lane.id

            row_frame = QFrame()
            row_frame.setObjectName("MappingRow")
            row_frame.setStyleSheet(
                f"#MappingRow {{ border-left: 4px solid {lane.color}; }}"
            )
            row_layout = QHBoxLayout(row_frame)
            row_layout.setContentsMargins(12, 10, 12, 10)
            row_layout.setSpacing(10)

            info_col = QVBoxLayout()
            info_col.setSpacing(4)
            lane_title = QLabel(lane.name)
            lane_title.setObjectName("MappingTitle")
            info_col.addWidget(lane_title)

            notes_row = QHBoxLayout()
            notes_row.setSpacing(6)
            if not notes:
                empty_lbl = QLabel("Aucune note assignée")
                empty_lbl.setObjectName("MutedSmall")
                notes_row.addWidget(empty_lbl)
            else:
                for note in notes:
                    chip = QFrame()
                    chip.setObjectName("NoteChip")
                    chip_layout = QHBoxLayout(chip)
                    chip_layout.setContentsMargins(7, 2, 4, 2)
                    chip_layout.setSpacing(4)

                    chip_lbl = QLabel(f"Note {note}")
                    chip_lbl.setObjectName("MonoSmall")
                    chip_layout.addWidget(chip_lbl)

                    rm_btn = QPushButton("×")
                    rm_btn.setObjectName("ChipRemoveButton")
                    rm_btn.setToolTip("Retirer cette note")
                    rm_btn.clicked.connect(
                        lambda _=False, lid=lane.id, n=note: self._remove_note(lid, n)
                    )
                    chip_layout.addWidget(rm_btn)
                    notes_row.addWidget(chip)

            notes_row.addStretch(1)
            info_col.addLayout(notes_row)
            row_layout.addLayout(info_col, 1)

            learn_btn = QPushButton(
                "Frappez le pad..." if is_learning else "Apprendre (MIDI)"
            )
            learn_btn.setObjectName("LearnButtonActive" if is_learning else "SecondaryButton")
            learn_btn.clicked.connect(
                lambda _=False, lid=lane.id, lname=lane.name: self._toggle_learn(lid, lname)
            )
            row_layout.addWidget(learn_btn)

            self._rows_container.addWidget(row_frame)

    def _remove_note(self, lane_id: str, note: int) -> None:
        self.midi.remove_note_from_lane(lane_id, note)
        self.refresh_rows()
        self.mapping_updated.emit()

    def _toggle_learn(self, lane_id: str, lane_name: str) -> None:
        if self.midi.learning_lane_id == lane_id:
            self.midi.stop_learn()
            self._status_label.setText("Apprentissage annulé.")
        else:
            self.midi.start_learn(lane_id)
            self._status_label.setText(
                f"En écoute pour « {lane_name} » : frappez votre pad MIDI..."
            )
        self.refresh_rows()

    def closeEvent(self, event) -> None:
        self.midi.stop_learn()
        super().closeEvent(event)

    def reject(self) -> None:
        self.midi.stop_learn()
        super().reject()

    def accept(self) -> None:
        self.midi.stop_learn()
        super().accept()
