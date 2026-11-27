"""Fenêtre principale et moteur de jeu BOOM BAP ORBIT (PySide6)."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from PySide6.QtCore import QEvent, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QKeyEvent, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from .audio import BoomBapAudio
from .midi import MidiManager
from .midi_modal import MidiConfigDialog
from .patterns import (
    BOOM_BAP_PATTERNS,
    DRUM_LANES,
    LANE_BY_ID,
    DrumLane,
    DrumPattern,
    PatternEvent,
    build_pattern_events,
)
from .renderer import OrbitWidget
from .styles import APP_STYLESHEET


TIMING_WINDOWS = {
    "PERFECT": 35.0,
    "GREAT": 75.0,
    "OK": 115.0,
}


@dataclass
class NoteInstance:
    key: str
    bar_index: int
    lane_id: str
    step: int
    phase: float
    target_time_ms: float
    status: str = "pending"  # 'pending' | 'hit' | 'missed'
    guide_played: bool = False


@dataclass
class GameStats:
    score: int = 0
    combo: int = 0
    max_combo: int = 0
    perfect: int = 0
    great: int = 0
    ok: int = 0
    miss: int = 0
    recent_deltas: List[float] = field(default_factory=list)


class TimingMeterWidget(QWidget):
    """Barre visuelle indiquant le décalage moyen tôt (-) / pocket (0) / tard (+)."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(14)
        self._avg_ms: Optional[float] = None

    def set_average_ms(self, avg_ms: Optional[float]) -> None:
        self._avg_ms = avg_ms
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        w = float(self.width())
        h = float(self.height())
        track_rect = QRectF(0.5, 1.0, w - 1.0, h - 2.0)

        painter.setBrush(QColor("#0c0d12"))
        painter.setPen(QPen(QColor(255, 255, 255, 42), 1.0))
        painter.drawRoundedRect(track_rect, 6.0, 6.0)

        # Zone verte centrale (pocket)
        zone_x = w * 0.38
        zone_w = w * 0.24
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(56, 229, 140, 64))
        painter.drawRect(QRectF(zone_x, 2.0, zone_w, h - 4.0))

        # Aiguille
        if self._avg_ms is None:
            pct = 0.50
        else:
            clamped = max(-100.0, min(100.0, self._avg_ms))
            pct = 0.50 + (clamped / 100.0) * 0.46

        needle_x = pct * w - 3.0
        painter.setBrush(QColor("#2de2e6"))
        painter.drawRoundedRect(QRectF(needle_x, 2.0, 6.0, h - 4.0), 3.0, 3.0)
        painter.end()


class ClickableLegendItem(QFrame):
    """Élément cliquable de légende pour tester un pad à la souris."""

    clicked = Signal(str)

    def __init__(self, lane: DrumLane, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.lane_id = lane.id
        self.setObjectName("LegendItem")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(
            f"#LegendItem {{ border-left: 4px solid {lane.color}; }}"
        )

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.lane_id)
        super().mousePressEvent(event)


class BoomBapWindow(QMainWindow):
    """Fenêtre principale du jeu BOOM BAP ORBIT en PySide6."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("BOOM BAP ORBIT — Jeu de Batterie MIDI 90 BPM")
        self.resize(1380, 860)
        self.setMinimumSize(1060, 700)
        self.setStyleSheet(APP_STYLESHEET)

        self.audio = BoomBapAudio()
        self.midi = MidiManager(self)

        self.selected_pattern: DrumPattern = BOOM_BAP_PATTERNS[0]
        self.bpm: int = self.selected_pattern.default_bpm
        self.swing_pct: int = self.selected_pattern.default_swing
        self.offset_ms: int = 0
        self.count_in_enabled: bool = True
        self.guide_audio_enabled: bool = True
        self.clockwise: bool = True

        self.is_playing: bool = False
        self.zero_time_ms: float = 0.0
        self.last_beat_triggered: Optional[str] = None

        self.pattern_events: List[PatternEvent] = build_pattern_events(
            self.selected_pattern, self.swing_pct
        )
        self.note_instances: Dict[str, NoteInstance] = {}
        self.generated_max_bar: int = -1
        self.stats = GameStats()

        self._legend_note_labels: Dict[str, QLabel] = {}

        self._build_ui()
        self._bind_signals()
        self._populate_patterns()
        self._render_legend()
        self._update_all_stats_ui()

        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

        self.midi.init()

        self._frame_timer = QTimer(self)
        self._frame_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._frame_timer.setInterval(16)
        self._frame_timer.timeout.connect(self._loop)
        self._frame_timer.start()

    def _build_ui(self) -> None:
        root_widget = QWidget()
        root_widget.setObjectName("RootContainer")
        self.setCentralWidget(root_widget)

        outer_layout = QVBoxLayout(root_widget)
        outer_layout.setContentsMargins(16, 12, 16, 12)
        outer_layout.setSpacing(12)

        # ── Topbar ─────────────────────────────────────────────────────────────
        topbar = QFrame()
        topbar.setObjectName("TopBar")
        top_layout = QHBoxLayout(topbar)
        top_layout.setContentsMargins(14, 9, 14, 9)
        top_layout.setSpacing(12)

        badge = QLabel("90 BPM")
        badge.setObjectName("BrandBadge")
        top_layout.addWidget(badge)

        brand_text = QVBoxLayout()
        brand_text.setSpacing(0)
        title = QLabel("BOOM BAP ORBIT")
        title.setObjectName("BrandTitle")
        subtitle = QLabel("Jeu de rythme circulaire pour batterie électronique MIDI")
        subtitle.setObjectName("BrandSubtitle")
        brand_text.addWidget(title)
        brand_text.addWidget(subtitle)
        top_layout.addLayout(brand_text)

        top_layout.addStretch(1)

        midi_pill = QFrame()
        midi_pill.setObjectName("MidiPill")
        pill_layout = QHBoxLayout(midi_pill)
        pill_layout.setContentsMargins(10, 5, 12, 5)
        pill_layout.setSpacing(8)
        self.midi_dot = QLabel()
        self.midi_dot.setFixedSize(10, 10)
        self._set_midi_dot_color("#6c768d")
        self.midi_status_text = QLabel("Initialisation MIDI...")
        self.midi_status_text.setObjectName("MidiStatusText")
        pill_layout.addWidget(self.midi_dot)
        pill_layout.addWidget(self.midi_status_text)
        top_layout.addWidget(midi_pill)

        self.midi_input_combo = QComboBox()
        self.midi_input_combo.setMinimumWidth(190)
        self.midi_input_combo.addItem("Toutes les entrées MIDI", "all")
        self.midi_input_combo.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        top_layout.addWidget(self.midi_input_combo)

        self.btn_midi_config = QPushButton("Config Pads MIDI")
        self.btn_midi_config.setObjectName("SecondaryButton")
        self.btn_midi_config.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        top_layout.addWidget(self.btn_midi_config)

        outer_layout.addWidget(topbar)

        # ── Workspace 3 colonnes ───────────────────────────────────────────────
        workspace = QHBoxLayout()
        workspace.setSpacing(14)
        outer_layout.addLayout(workspace, 1)

        # Colonne gauche
        left_scroll = self._wrap_scroll_panel(self._build_left_panel(), 315)
        workspace.addWidget(left_scroll)

        # Scène centrale
        center_widget = self._build_center_stage()
        workspace.addWidget(center_widget, 1)

        # Colonne droite
        right_scroll = self._wrap_scroll_panel(self._build_right_panel(), 310)
        workspace.addWidget(right_scroll)

    def _wrap_scroll_panel(self, content: QWidget, width: int) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFixedWidth(width)
        scroll.setWidget(content)
        return scroll

    def _build_left_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 4, 0)
        layout.setSpacing(12)

        # Carte Pattern Boom Bap
        card_pattern = QFrame()
        card_pattern.setObjectName("Card")
        cp = QVBoxLayout(card_pattern)
        cp.setContentsMargins(14, 12, 14, 12)
        cp.setSpacing(10)

        hdr = QHBoxLayout()
        lbl = QLabel("PATTERN BOOM BAP")
        lbl.setObjectName("CardTitle")
        self.pattern_difficulty = QLabel("Classique")
        self.pattern_difficulty.setObjectName("TagCyan")
        hdr.addWidget(lbl)
        hdr.addStretch(1)
        hdr.addWidget(self.pattern_difficulty)
        cp.addLayout(hdr)

        groove_lbl = QLabel("Groove à jouer")
        groove_lbl.setObjectName("FieldLabel")
        cp.addWidget(groove_lbl)

        self.pattern_combo = QComboBox()
        self.pattern_combo.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        cp.addWidget(self.pattern_combo)

        self.pattern_description = QLabel()
        self.pattern_description.setWordWrap(True)
        self.pattern_description.setObjectName("MutedDesc")
        cp.addWidget(self.pattern_description)

        # Tempo slider
        bpm_row = QHBoxLayout()
        bpm_lbl = QLabel("Tempo")
        bpm_lbl.setObjectName("ControlLabel")
        self.bpm_value_lbl = QLabel("90 BPM")
        self.bpm_value_lbl.setObjectName("MonoVal")
        self.btn_reset_bpm = QPushButton("90")
        self.btn_reset_bpm.setObjectName("MiniButton")
        self.btn_reset_bpm.setToolTip("Revenir à 90 BPM")
        self.btn_reset_bpm.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        bpm_row.addWidget(bpm_lbl)
        bpm_row.addStretch(1)
        bpm_row.addWidget(self.bpm_value_lbl)
        bpm_row.addWidget(self.btn_reset_bpm)
        cp.addLayout(bpm_row)

        self.bpm_slider = QSlider(Qt.Orientation.Horizontal)
        self.bpm_slider.setRange(60, 130)
        self.bpm_slider.setValue(90)
        self.bpm_slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        cp.addWidget(self.bpm_slider)

        # Swing slider
        swing_row = QHBoxLayout()
        swing_lbl = QLabel("Swing MPC (16e notes)")
        swing_lbl.setObjectName("ControlLabel")
        self.swing_value_lbl = QLabel("56%")
        self.swing_value_lbl.setObjectName("MonoVal")
        swing_row.addWidget(swing_lbl)
        swing_row.addStretch(1)
        swing_row.addWidget(self.swing_value_lbl)
        cp.addLayout(swing_row)

        self.swing_slider = QSlider(Qt.Orientation.Horizontal)
        self.swing_slider.setRange(50, 64)
        self.swing_slider.setValue(56)
        self.swing_slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        cp.addWidget(self.swing_slider)

        # Calibration slider
        off_row = QHBoxLayout()
        off_lbl = QLabel("Calibration latence MIDI")
        off_lbl.setObjectName("ControlLabel")
        self.offset_value_lbl = QLabel("0 ms")
        self.offset_value_lbl.setObjectName("MonoVal")
        off_row.addWidget(off_lbl)
        off_row.addStretch(1)
        off_row.addWidget(self.offset_value_lbl)
        cp.addLayout(off_row)

        self.offset_slider = QSlider(Qt.Orientation.Horizontal)
        self.offset_slider.setRange(-60, 60)
        self.offset_slider.setSingleStep(2)
        self.offset_slider.setValue(0)
        self.offset_slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        cp.addWidget(self.offset_slider)

        layout.addWidget(card_pattern)

        # Carte Audio & Ambiance
        card_audio = QFrame()
        card_audio.setObjectName("Card")
        ca = QVBoxLayout(card_audio)
        ca.setContentsMargins(14, 12, 14, 12)
        ca.setSpacing(6)

        ca_title = QLabel("AUDIO & AMBIANCE")
        ca_title.setObjectName("CardTitle")
        ca.addWidget(ca_title)

        self.chk_metronome = QCheckBox("Métronome (clic temps)")
        self.chk_count_in = QCheckBox("Décompte 4 temps (Count-in)")
        self.chk_kit_audio = QCheckBox("Son batterie synthétisée")
        self.chk_guide_audio = QCheckBox("Son guide du pattern (auto)")
        self.chk_backing = QCheckBox("Nappe Lo-Fi / Basse Boom Bap")
        self.chk_clockwise = QCheckBox("Rotation horaire (sinon anti-horaire)")

        for chk in (
            self.chk_metronome,
            self.chk_count_in,
            self.chk_kit_audio,
            self.chk_guide_audio,
            self.chk_backing,
            self.chk_clockwise,
        ):
            chk.setChecked(True)
            chk.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            ca.addWidget(chk)

        layout.addWidget(card_audio)

        # Carte Légende & Clavier Test
        card_legend = QFrame()
        card_legend.setObjectName("Card")
        cl = QVBoxLayout(card_legend)
        cl.setContentsMargins(14, 12, 14, 12)
        cl.setSpacing(8)

        cl_hdr = QHBoxLayout()
        cl_title = QLabel("CERCLES & CLAVIER TEST")
        cl_title.setObjectName("CardTitle")
        cl_sub = QLabel("Intérieur → Extérieur")
        cl_sub.setObjectName("MutedSmall")
        cl_hdr.addWidget(cl_title)
        cl_hdr.addStretch(1)
        cl_hdr.addWidget(cl_sub)
        cl.addLayout(cl_hdr)

        self.legend_layout = QVBoxLayout()
        self.legend_layout.setSpacing(7)
        cl.addLayout(self.legend_layout)

        layout.addWidget(card_legend)
        layout.addStretch(1)
        return panel

    def _build_center_stage(self) -> QWidget:
        stage = QWidget()
        layout = QVBoxLayout(stage)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        # Barre transport
        transport = QFrame()
        transport.setObjectName("TransportBar")
        tl = QHBoxLayout(transport)
        tl.setContentsMargins(12, 9, 12, 9)
        tl.setSpacing(10)

        self.btn_play_pause = QPushButton("▶ Démarrer")
        self.btn_play_pause.setObjectName("PrimaryLargeButton")
        self.btn_play_pause.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        tl.addWidget(self.btn_play_pause)

        self.btn_stop = QPushButton("■ Stop / Reset")
        self.btn_stop.setObjectName("SecondaryButton")
        self.btn_stop.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        tl.addWidget(self.btn_stop)

        tl.addStretch(1)

        bar_chip, self.hud_bar = self._make_hud_chip("MESURE", "1")
        beat_chip, self.hud_beat = self._make_hud_chip("TEMPS", "1 / 4")
        tl.addWidget(bar_chip)
        tl.addWidget(beat_chip)

        layout.addWidget(transport)

        # Canvas circulaire rotatif
        self.orbit_widget = OrbitWidget()
        layout.addWidget(self.orbit_widget, 1)

        # Moniteur MIDI
        monitor = QFrame()
        monitor.setObjectName("MidiMonitor")
        ml = QHBoxLayout(monitor)
        ml.setContentsMargins(12, 7, 12, 7)
        ml.setSpacing(8)
        m_lbl = QLabel("Signal MIDI reçu :")
        m_lbl.setObjectName("MonitorLabel")
        self.last_midi_monitor = QLabel(
            "En attente d'une frappe (batterie MIDI ou touches Espace / F / J / K)..."
        )
        self.last_midi_monitor.setObjectName("MonitorVal")
        ml.addWidget(m_lbl)
        ml.addWidget(self.last_midi_monitor, 1)
        layout.addWidget(monitor)

        return stage

    def _make_hud_chip(self, label_text: str, init_val: str) -> tuple[QFrame, QLabel]:
        chip = QFrame()
        chip.setObjectName("HudChip")
        lay = QVBoxLayout(chip)
        lay.setContentsMargins(10, 4, 10, 4)
        lay.setSpacing(0)
        lbl = QLabel(label_text)
        lbl.setObjectName("HudLabel")
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        val = QLabel(init_val)
        val.setObjectName("HudNum")
        val.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(lbl)
        lay.addWidget(val)
        return chip, val

    def _build_right_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(4, 0, 0, 0)
        layout.setSpacing(12)

        # Carte Performance
        card_perf = QFrame()
        card_perf.setObjectName("Card")
        cp = QVBoxLayout(card_perf)
        cp.setContentsMargins(14, 12, 14, 12)
        cp.setSpacing(10)

        hdr = QHBoxLayout()
        lbl = QLabel("PERFORMANCE")
        lbl.setObjectName("CardTitle")
        self.rank_badge = QLabel("POCKET")
        self.rank_badge.setObjectName("TagGold")
        hdr.addWidget(lbl)
        hdr.addStretch(1)
        hdr.addWidget(self.rank_badge)
        cp.addLayout(hdr)

        score_lbl = QLabel("SCORE")
        score_lbl.setObjectName("ScoreLabel")
        score_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.stat_score = QLabel("0")
        self.stat_score.setObjectName("ScoreNumber")
        self.stat_score.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cp.addWidget(score_lbl)
        cp.addWidget(self.stat_score)

        grid = QGridLayout()
        grid.setSpacing(8)
        b1, self.stat_combo = self._make_stat_box("0", "Combo")
        b2, self.stat_max_combo = self._make_stat_box("0", "Max Combo")
        b3, self.stat_accuracy = self._make_stat_box("100%", "Précision")
        b4, self.stat_multiplier = self._make_stat_box("x1", "Multiplicateur")
        grid.addWidget(b1, 0, 0)
        grid.addWidget(b2, 0, 1)
        grid.addWidget(b3, 1, 0)
        grid.addWidget(b4, 1, 1)
        cp.addLayout(grid)

        # Jauge tôt / tard
        meter_lbls = QHBoxLayout()
        for txt in ("TÔT (-100ms)", "POCKET (0ms)", "TARD (+100ms)"):
            m = QLabel(txt)
            m.setObjectName("MutedSmall")
            meter_lbls.addWidget(m)
            if txt != "TARD (+100ms)":
                meter_lbls.addStretch(1)
        cp.addLayout(meter_lbls)

        self.timing_meter = TimingMeterWidget()
        cp.addWidget(self.timing_meter)

        self.timing_avg_text = QLabel("Décalage moyen : -- ms")
        self.timing_avg_text.setObjectName("MutedDesc")
        self.timing_avg_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cp.addWidget(self.timing_avg_text)

        layout.addWidget(card_perf)

        # Carte Détails des frappes
        card_details = QFrame()
        card_details.setObjectName("Card")
        cd = QVBoxLayout(card_details)
        cd.setContentsMargins(14, 12, 14, 12)
        cd.setSpacing(7)

        cd_title = QLabel("DÉTAILS DES FRAPPES")
        cd_title.setObjectName("CardTitle")
        cd.addWidget(cd_title)

        r_perf, self.count_perfect = self._make_judgment_row("PERFECT (±35 ms)", "#ffd166")
        r_great, self.count_great = self._make_judgment_row("GREAT (±75 ms)", "#38e58c")
        r_ok, self.count_ok = self._make_judgment_row("OK (±115 ms)", "#2de2e6")
        r_miss, self.count_miss = self._make_judgment_row("RATÉ (MISS)", "#ff4d6d")
        for row in (r_perf, r_great, r_ok, r_miss):
            cd.addWidget(row)

        layout.addWidget(card_details)

        # Carte Comment jouer
        card_help = QFrame()
        card_help.setObjectName("Card")
        ch = QVBoxLayout(card_help)
        ch.setContentsMargins(14, 12, 14, 12)
        ch.setSpacing(6)

        ch_title = QLabel("COMMENT JOUER")
        ch_title.setObjectName("CardTitle")
        ch.addWidget(ch_title)

        tips = QLabel(
            "• Branchez votre batterie électronique en USB-MIDI (détection automatique).\n"
            "• Chaque cercle correspond à un élément. Les logos tournent au tempo 90 BPM.\n"
            "• Frappez l'élément quand son logo traverse le faisceau lumineux en haut (12h).\n"
            "• Si un pad déclenche une autre note, utilisez Config Pads MIDI.\n"
            "• Clavier test : Espace (Kick), F (Snare), J (Hi-Hat), K (Open HH), Entrée (Play/Pause)."
        )
        tips.setWordWrap(True)
        tips.setObjectName("MutedDesc")
        ch.addWidget(tips)

        layout.addWidget(card_help)
        layout.addStretch(1)
        return panel

    def _make_stat_box(self, init_val: str, label: str) -> tuple[QFrame, QLabel]:
        box = QFrame()
        box.setObjectName("StatBox")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(8, 7, 8, 7)
        lay.setSpacing(2)
        val_lbl = QLabel(init_val)
        val_lbl.setObjectName("StatVal")
        val_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        txt_lbl = QLabel(label)
        txt_lbl.setObjectName("StatLbl")
        txt_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(val_lbl)
        lay.addWidget(txt_lbl)
        return box, val_lbl

    def _make_judgment_row(self, title: str, color: str) -> tuple[QFrame, QLabel]:
        row = QFrame()
        row.setObjectName("JudgmentRow")
        lay = QHBoxLayout(row)
        lay.setContentsMargins(9, 5, 9, 5)
        lbl = QLabel(title)
        lbl.setStyleSheet(f"color: {color}; font-size: 12px; font-weight: 600;")
        cnt = QLabel("0")
        cnt.setObjectName("MonoVal")
        cnt.setStyleSheet(f"color: {color};")
        lay.addWidget(lbl)
        lay.addStretch(1)
        lay.addWidget(cnt)
        return row, cnt

    def _bind_signals(self) -> None:
        self.btn_play_pause.clicked.connect(self._on_play_pause_clicked)
        self.btn_stop.clicked.connect(lambda: self.stop_game(reset_stats=True))

        self.pattern_combo.currentIndexChanged.connect(self._on_pattern_changed)
        self.bpm_slider.valueChanged.connect(self._set_bpm)
        self.btn_reset_bpm.clicked.connect(lambda: self._set_bpm(90))
        self.swing_slider.valueChanged.connect(self._on_swing_changed)
        self.offset_slider.valueChanged.connect(self._on_offset_changed)

        self.chk_metronome.toggled.connect(
            lambda checked: setattr(self.audio, "metronome_enabled", checked)
        )
        self.chk_count_in.toggled.connect(
            lambda checked: setattr(self, "count_in_enabled", checked)
        )
        self.chk_kit_audio.toggled.connect(
            lambda checked: setattr(self.audio, "kit_enabled", checked)
        )
        self.chk_guide_audio.toggled.connect(
            lambda checked: setattr(self, "guide_audio_enabled", checked)
        )
        self.chk_backing.toggled.connect(
            lambda checked: setattr(self.audio, "backing_enabled", checked)
        )
        self.chk_clockwise.toggled.connect(
            lambda checked: setattr(self, "clockwise", checked)
        )

        self.midi_input_combo.currentIndexChanged.connect(self._on_midi_input_changed)
        self.btn_midi_config.clicked.connect(self._open_midi_modal)

        self.midi.drum_hit.connect(self.handle_drum_hit)
        self.midi.status_changed.connect(self._update_midi_status_ui)
        self.midi.raw_midi.connect(self._update_midi_monitor)

    def _populate_patterns(self) -> None:
        self.pattern_combo.blockSignals(True)
        self.pattern_combo.clear()
        for pat in BOOM_BAP_PATTERNS:
            self.pattern_combo.addItem(pat.name, pat.id)
        self.pattern_combo.blockSignals(False)
        self._update_pattern_meta()

    def _update_pattern_meta(self) -> None:
        self.pattern_difficulty.setText(self.selected_pattern.difficulty)
        self.pattern_description.setText(self.selected_pattern.description)

    def _render_legend(self) -> None:
        while self.legend_layout.count():
            item = self.legend_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        self._legend_note_labels.clear()

        for idx, lane in enumerate(DRUM_LANES):
            item = ClickableLegendItem(lane)
            item.clicked.connect(self._on_legend_clicked)
            lay = QHBoxLayout(item)
            lay.setContentsMargins(10, 6, 10, 6)
            lay.setSpacing(8)

            left = QVBoxLayout()
            left.setSpacing(1)
            name_lbl = QLabel(f"{idx + 1}. {lane.name}")
            name_lbl.setStyleSheet("font-weight: 700; font-size: 12px; color: #f3f5f9;")
            notes = self.midi.mapping.get(lane.id, [])
            notes_txt = ", ".join(str(n) for n in notes) if notes else "Non assigné"
            notes_lbl = QLabel(f"MIDI : {notes_txt}")
            notes_lbl.setObjectName("MutedSmall")
            self._legend_note_labels[lane.id] = notes_lbl

            left.addWidget(name_lbl)
            left.addWidget(notes_lbl)
            lay.addLayout(left, 1)

            key_cap = QLabel(lane.key_label)
            key_cap.setObjectName("KeyCap")
            lay.addWidget(key_cap)

            self.legend_layout.addWidget(item)

    def _on_legend_clicked(self, lane_id: str) -> None:
        self.audio.ensure_started()
        self.handle_drum_hit(lane_id, 0.9, time.perf_counter() * 1000.0)

    def _on_play_pause_clicked(self) -> None:
        self.audio.ensure_started()
        if self.is_playing:
            self.stop_game(reset_stats=False)
        else:
            self.start_game()

    def _on_pattern_changed(self, _index: int) -> None:
        pat_id = self.pattern_combo.currentData()
        found = next((p for p in BOOM_BAP_PATTERNS if p.id == pat_id), None)
        if found is None:
            return
        self.selected_pattern = found
        self.swing_pct = found.default_swing
        self.swing_slider.blockSignals(True)
        self.swing_slider.setValue(self.swing_pct)
        self.swing_slider.blockSignals(False)
        self.swing_value_lbl.setText(f"{self.swing_pct}%")
        self._update_pattern_meta()
        self._rebuild_pattern()

    def _on_swing_changed(self, value: int) -> None:
        self.swing_pct = int(value)
        self.swing_value_lbl.setText(f"{self.swing_pct}%")
        self._rebuild_pattern()

    def _on_offset_changed(self, value: int) -> None:
        self.offset_ms = int(value)
        sign = "+" if self.offset_ms > 0 else ""
        self.offset_value_lbl.setText(f"{sign}{self.offset_ms} ms")

    def _on_midi_input_changed(self, _index: int) -> None:
        val = self.midi_input_combo.currentData()
        self.midi.set_selected_input(str(val or "all"))

    def _open_midi_modal(self) -> None:
        dlg = MidiConfigDialog(self.midi, self)
        dlg.mapping_updated.connect(self._render_legend)
        dlg.exec()

    def eventFilter(self, obj, event) -> bool:
        if (
            event.type() == QEvent.Type.KeyPress
            and isinstance(event, QKeyEvent)
            and not event.isAutoRepeat()
            and self.isActiveWindow()
            and QApplication.activeModalWidget() is None
        ):
            key = event.key()
            lane_map = {
                Qt.Key.Key_Space: "kick",
                Qt.Key.Key_F: "snare",
                Qt.Key.Key_J: "hihat",
                Qt.Key.Key_K: "openhh",
            }
            if key in lane_map:
                self.audio.ensure_started()
                self.handle_drum_hit(
                    lane_map[key], 0.95, time.perf_counter() * 1000.0
                )
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._on_play_pause_clicked()
                return True
        return super().eventFilter(obj, event)

    def _get_bar_duration_ms(self) -> float:
        return (60000.0 / max(40, self.bpm)) * 4.0

    def _set_bpm(self, new_bpm: int) -> None:
        new_bpm = int(new_bpm)
        old_bar_ms = self._get_bar_duration_ms()
        now_ms = time.perf_counter() * 1000.0

        if self.is_playing:
            bar_pos = (now_ms - self.zero_time_ms) / old_bar_ms
            self.bpm = new_bpm
            new_bar_ms = self._get_bar_duration_ms()
            self.zero_time_ms = now_ms - bar_pos * new_bar_ms

            for inst in self.note_instances.values():
                if inst.status == "pending":
                    inst.target_time_ms = (
                        self.zero_time_ms + (inst.bar_index + inst.phase) * new_bar_ms
                    )
        else:
            self.bpm = new_bpm

        self.bpm_slider.blockSignals(True)
        self.bpm_slider.setValue(new_bpm)
        self.bpm_slider.blockSignals(False)
        self.bpm_value_lbl.setText(f"{new_bpm} BPM")

    def _rebuild_pattern(self) -> None:
        self.pattern_events = build_pattern_events(self.selected_pattern, self.swing_pct)
        if self.is_playing:
            now_ms = time.perf_counter() * 1000.0
            bar_ms = self._get_bar_duration_ms()
            current_bar = max(0, math.floor((now_ms - self.zero_time_ms) / bar_ms))
            for key in [
                k
                for k, inst in self.note_instances.items()
                if inst.bar_index > current_bar and inst.status == "pending"
            ]:
                del self.note_instances[key]
            self.generated_max_bar = current_bar
            self._ensure_notes_until_bar(current_bar + 1)
        else:
            self.note_instances.clear()
            self.generated_max_bar = -1

    def start_game(self) -> None:
        self.audio.ensure_started()
        self.stats = GameStats()
        self._update_all_stats_ui()

        self.note_instances.clear()
        self.generated_max_bar = -1
        self.last_beat_triggered = None

        bar_ms = self._get_bar_duration_ms()
        now_ms = time.perf_counter() * 1000.0
        self.zero_time_ms = now_ms + bar_ms if self.count_in_enabled else now_ms

        self._ensure_notes_until_bar(1)
        self.is_playing = True
        self.btn_play_pause.setText("❚❚ Pause / Arrêter")

    def stop_game(self, reset_stats: bool = True) -> None:
        self.is_playing = False
        self.btn_play_pause.setText("▶ Démarrer")
        self.hud_bar.setText("1")
        self.hud_beat.setText("1 / 4")

        if reset_stats:
            self.stats = GameStats()
            self.note_instances.clear()
            self.generated_max_bar = -1
            self._update_all_stats_ui()

    def _ensure_notes_until_bar(self, target_max_bar: int) -> None:
        bar_ms = self._get_bar_duration_ms()
        while self.generated_max_bar < target_max_bar:
            self.generated_max_bar += 1
            bar_idx = self.generated_max_bar
            for ev in self.pattern_events:
                key = f"{bar_idx}:{ev.lane_id}:{ev.step}"
                self.note_instances[key] = NoteInstance(
                    key=key,
                    bar_index=bar_idx,
                    lane_id=ev.lane_id,
                    step=ev.step,
                    phase=ev.phase,
                    target_time_ms=self.zero_time_ms + (bar_idx + ev.phase) * bar_ms,
                )

        min_keep_bar = target_max_bar - 3
        for key in [
            k for k, inst in self.note_instances.items() if inst.bar_index < min_keep_bar
        ]:
            del self.note_instances[key]

    def handle_drum_hit(self, lane_id: str, velocity: float, hit_time_ms: float) -> None:
        lane = LANE_BY_ID.get(lane_id)
        if lane is None:
            return

        self.audio.play_drum(lane_id, velocity)

        effective_hit_ms = hit_time_ms + self.offset_ms
        if not self.is_playing or effective_hit_ms < self.zero_time_ms - TIMING_WINDOWS["OK"]:
            self.orbit_widget.trigger_hit_effect(
                lane_id, lane.color, "", lane.color, False
            )
            return

        best_note: Optional[NoteInstance] = None
        best_abs_delta = float("inf")
        best_signed_delta = 0.0

        for inst in self.note_instances.values():
            if inst.lane_id != lane_id or inst.status != "pending":
                continue
            signed_delta = effective_hit_ms - inst.target_time_ms
            abs_delta = abs(signed_delta)
            if abs_delta <= TIMING_WINDOWS["OK"] and abs_delta < best_abs_delta:
                best_abs_delta = abs_delta
                best_signed_delta = signed_delta
                best_note = inst

        if best_note is None:
            self.orbit_widget.trigger_hit_effect(
                lane_id, lane.color, "", lane.color, False
            )
            return

        best_note.status = "hit"

        if best_abs_delta <= TIMING_WINDOWS["PERFECT"]:
            label = "PERFECT!"
            color = "#ffd166"
            base_points = 100
            is_great_or_better = True
            self.stats.perfect += 1
        elif best_abs_delta <= TIMING_WINDOWS["GREAT"]:
            label = "GREAT"
            color = "#38e58c"
            base_points = 60
            is_great_or_better = True
            self.stats.great += 1
        else:
            early_late = "TÔT" if best_signed_delta < 0 else "TARD"
            label = f"OK · {early_late}"
            color = "#2de2e6"
            base_points = 25
            is_great_or_better = False
            self.stats.ok += 1

        self.stats.combo += 1
        if self.stats.combo > self.stats.max_combo:
            self.stats.max_combo = self.stats.combo

        mult = self._get_multiplier()
        self.stats.score += base_points * mult

        self.stats.recent_deltas.append(best_signed_delta)
        if len(self.stats.recent_deltas) > 16:
            self.stats.recent_deltas.pop(0)

        self.orbit_widget.trigger_hit_effect(
            lane_id, lane.color, label, color, is_great_or_better
        )
        self._update_all_stats_ui()

    def _get_multiplier(self) -> int:
        if self.stats.combo >= 32:
            return 4
        if self.stats.combo >= 16:
            return 3
        if self.stats.combo >= 8:
            return 2
        return 1

    def _loop(self) -> None:
        now_ms = time.perf_counter() * 1000.0
        bar_ms = self._get_bar_duration_ms()

        if self.is_playing:
            elapsed_ms = now_ms - self.zero_time_ms
            bar_progress = elapsed_ms / bar_ms
            current_bar = math.floor(bar_progress)
            current_phase = (bar_progress % 1.0) % 1.0
            beat_number = min(4, int(current_phase * 4.0) + 1)
            is_count_in = bar_progress < 0.0
            count_in_value = beat_number

            beat_key = f"{current_bar}:{beat_number}"
            if beat_key != self.last_beat_triggered:
                self.last_beat_triggered = beat_key
                beat_index = beat_number - 1
                self.audio.play_metronome_click(beat_index == 0)
                self.orbit_widget.trigger_beat_pulse(beat_index == 0)

                if not is_count_in:
                    self.audio.play_backing_step(current_bar, beat_index, self.bpm)

                self.hud_bar.setText("PRÊT" if is_count_in else str(current_bar + 1))
                self.hud_beat.setText(f"{beat_number} / 4")

            active_bar = max(0, current_bar)
            self._ensure_notes_until_bar(active_bar + 1)

            stats_dirty = False
            for inst in self.note_instances.values():
                if inst.bar_index >= 0 and not inst.guide_played:
                    ms_until_target = inst.target_time_ms - now_ms
                    if ms_until_target < -20.0:
                        inst.guide_played = True
                    elif self.guide_audio_enabled and ms_until_target <= 45.0:
                        inst.guide_played = True
                        if inst.status != "hit":
                            self.audio.play_drum(
                                inst.lane_id,
                                velocity=0.58,
                                force=True,
                                delay_sec=max(0.0, ms_until_target / 1000.0),
                            )

                if (
                    inst.status == "pending"
                    and (now_ms - inst.target_time_ms) > TIMING_WINDOWS["OK"]
                ):
                    inst.status = "missed"
                    self.stats.miss += 1
                    self.stats.combo = 0
                    self.orbit_widget.trigger_miss_effect(inst.lane_id)
                    stats_dirty = True

            if stats_dirty:
                self._update_all_stats_ui()

            display_notes = self._get_circle_display_notes(current_bar, current_phase)
            self.orbit_widget.set_render_state(
                {
                    "current_phase": current_phase,
                    "bpm": self.bpm,
                    "beat_number": beat_number,
                    "combo": self.stats.combo,
                    "is_playing": True,
                    "is_count_in": is_count_in,
                    "count_in_value": count_in_value,
                    "clockwise": self.clockwise,
                    "notes": display_notes,
                }
            )
        else:
            preview_notes = [
                {
                    "lane_id": ev.lane_id,
                    "step": ev.step,
                    "phase": ev.phase,
                    "status": "pending",
                }
                for ev in self.pattern_events
            ]
            self.orbit_widget.set_render_state(
                {
                    "current_phase": 0.0,
                    "bpm": self.bpm,
                    "beat_number": 1,
                    "combo": 0,
                    "is_playing": False,
                    "is_count_in": False,
                    "count_in_value": 4,
                    "clockwise": self.clockwise,
                    "notes": preview_notes,
                }
            )

    def _get_circle_display_notes(
        self, current_bar: int, current_phase: float
    ) -> List[Dict[str, object]]:
        result: List[Dict[str, object]] = []
        for ev in self.pattern_events:
            diff = ev.phase - current_phase
            target_bar = current_bar
            if diff < -0.5:
                target_bar = current_bar + 1
            elif diff >= 0.5:
                target_bar = current_bar - 1

            status = "pending"
            if target_bar >= 0:
                inst = self.note_instances.get(f"{target_bar}:{ev.lane_id}:{ev.step}")
                if inst is not None:
                    status = inst.status

            result.append(
                {
                    "lane_id": ev.lane_id,
                    "step": ev.step,
                    "phase": ev.phase,
                    "status": status,
                }
            )
        return result

    def _update_all_stats_ui(self) -> None:
        s = self.stats
        formatted_score = f"{s.score:,}".replace(",", " ")
        self.stat_score.setText(formatted_score)
        self.stat_combo.setText(str(s.combo))
        self.stat_max_combo.setText(str(s.max_combo))
        self.stat_multiplier.setText(f"x{self._get_multiplier()}")

        self.count_perfect.setText(str(s.perfect))
        self.count_great.setText(str(s.great))
        self.count_ok.setText(str(s.ok))
        self.count_miss.setText(str(s.miss))

        total = s.perfect + s.great + s.ok + s.miss
        weighted = s.perfect + s.great * 0.75 + s.ok * 0.45
        accuracy = round((weighted / total) * 100) if total > 0 else 100
        self.stat_accuracy.setText(f"{accuracy}%")

        if total < 4:
            self.rank_badge.setText("POCKET")
        elif accuracy >= 94:
            self.rank_badge.setText("MPC MASTER")
        elif accuracy >= 82:
            self.rank_badge.setText("IN THE POCKET")
        elif accuracy >= 65:
            self.rank_badge.setText("GROOVY")
        else:
            self.rank_badge.setText("CALAGE...")

        if s.recent_deltas:
            avg = sum(s.recent_deltas) / len(s.recent_deltas)
            self.timing_meter.set_average_ms(avg)
            sign = "+" if avg > 0 else ""
            self.timing_avg_text.setText(f"Décalage moyen : {sign}{round(avg)} ms")
        else:
            self.timing_meter.set_average_ms(None)
            self.timing_avg_text.setText("Décalage moyen : -- ms")

    def _set_midi_dot_color(self, hex_color: str) -> None:
        self.midi_dot.setStyleSheet(
            f"background-color: {hex_color}; border-radius: 5px;"
        )

    def _update_midi_status_ui(
        self, state: str, text: str, port_names: List[str]
    ) -> None:
        color_map = {
            "connected": "#38e58c",
            "warning": "#ffd166",
            "error": "#ff4d6d",
        }
        self._set_midi_dot_color(color_map.get(state, "#6c768d"))
        self.midi_status_text.setText(text)

        current_val = self.midi_input_combo.currentData()
        self.midi_input_combo.blockSignals(True)
        self.midi_input_combo.clear()
        self.midi_input_combo.addItem("Toutes les entrées MIDI", "all")
        for name in port_names:
            self.midi_input_combo.addItem(name, name)
        if current_val in port_names:
            idx = self.midi_input_combo.findData(current_val)
            if idx >= 0:
                self.midi_input_combo.setCurrentIndex(idx)
        else:
            self.midi.set_selected_input("all")
        self.midi_input_combo.blockSignals(False)

    def _update_midi_monitor(
        self, note: int, velocity: int, device_name: str, matched_lanes: List[str]
    ) -> None:
        if matched_lanes:
            lane_names = ", ".join(
                LANE_BY_ID[lid].short_name if lid in LANE_BY_ID else lid
                for lid in matched_lanes
            )
            target_info = f"→ {lane_names}"
        else:
            target_info = "→ Non assigné (ouvrir Config Pads MIDI)"
        self.last_midi_monitor.setText(
            f"[{device_name}] Note #{note} · Vélocité {velocity} {target_info}"
        )

    def closeEvent(self, event) -> None:
        self._frame_timer.stop()
        self.midi.close()
        self.audio.close()
        super().closeEvent(event)
