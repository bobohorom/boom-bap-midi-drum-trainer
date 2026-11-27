"""Feuille de style QSS sombre Boom Bap inspirée de la version web."""

APP_STYLESHEET = """
QMainWindow, QWidget#RootContainer, QDialog#MidiConfigDialog {
    background-color: #0c0d12;
    color: #f3f5f9;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}

QFrame#TopBar {
    background-color: rgba(20, 23, 32, 235);
    border: 1px solid rgba(255, 255, 255, 22);
    border-radius: 14px;
}

QLabel#BrandBadge {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #ff8c38, stop:1 #ff4d6d);
    color: #ffffff;
    font-weight: 800;
    font-size: 12px;
    padding: 6px 10px;
    border-radius: 8px;
}

QLabel#BrandTitle {
    font-size: 17px;
    font-weight: 800;
    letter-spacing: 0.6px;
    color: #f3f5f9;
}

QLabel#BrandSubtitle {
    font-size: 12px;
    color: #9aa4b8;
}

QFrame#MidiPill {
    background-color: #1a1e2a;
    border: 1px solid rgba(255, 255, 255, 22);
    border-radius: 16px;
}

QLabel#MidiStatusText {
    font-size: 12px;
    color: #9aa4b8;
}

QFrame#Card {
    background-color: rgba(26, 30, 42, 235);
    border: 1px solid rgba(255, 255, 255, 22);
    border-radius: 14px;
}

QFrame#TransportBar {
    background-color: rgba(26, 30, 42, 235);
    border: 1px solid rgba(255, 255, 255, 22);
    border-radius: 14px;
}

QFrame#MidiMonitor {
    background-color: rgba(20, 23, 32, 235);
    border: 1px solid rgba(255, 255, 255, 22);
    border-radius: 10px;
}

QLabel#CardTitle {
    font-size: 13px;
    font-weight: 700;
    letter-spacing: 0.5px;
    color: #f3f5f9;
}

QLabel#ModalTitle {
    font-size: 16px;
    font-weight: 800;
    color: #f3f5f9;
}

QLabel#TagCyan {
    font-size: 11px;
    font-weight: 700;
    padding: 2px 9px;
    border-radius: 10px;
    background-color: rgba(45, 226, 230, 36);
    color: #2de2e6;
    border: 1px solid rgba(45, 226, 230, 80);
}

QLabel#TagGold {
    font-size: 11px;
    font-weight: 700;
    padding: 2px 9px;
    border-radius: 10px;
    background-color: rgba(255, 209, 102, 42);
    color: #ffd166;
    border: 1px solid rgba(255, 209, 102, 95);
}

QLabel#FieldLabel, QLabel#ControlLabel {
    font-size: 12px;
    color: #9aa4b8;
}

QLabel#MutedDesc {
    font-size: 12px;
    color: #9aa4b8;
}

QLabel#MutedSmall {
    font-size: 11px;
    color: #6c768d;
}

QLabel#MonoVal {
    font-family: Consolas, "Courier New", monospace;
    font-weight: 700;
    font-size: 13px;
    color: #f3f5f9;
}

QLabel#MonoSmall {
    font-family: Consolas, "Courier New", monospace;
    font-size: 11px;
    color: #f3f5f9;
}

QLabel#MonitorLabel {
    font-size: 12px;
    color: #6c768d;
}

QLabel#MonitorVal {
    font-family: Consolas, "Courier New", monospace;
    font-size: 12px;
    color: #2de2e6;
}

QComboBox {
    background-color: #0c0d12;
    color: #f3f5f9;
    border: 1px solid rgba(255, 255, 255, 42);
    border-radius: 8px;
    padding: 6px 10px;
    font-size: 12px;
}

QComboBox:hover, QComboBox:focus {
    border-color: #2de2e6;
}

QComboBox::drop-down {
    border: none;
    width: 20px;
}

QComboBox QAbstractItemView {
    background-color: #141720;
    color: #f3f5f9;
    border: 1px solid rgba(255, 255, 255, 42);
    selection-background-color: #23293a;
    selection-color: #ffd166;
}

QSlider::groove:horizontal {
    height: 6px;
    background: #0c0d12;
    border-radius: 3px;
    border: 1px solid rgba(255, 255, 255, 24);
}

QSlider::sub-page:horizontal {
    background: #ff8c38;
    border-radius: 3px;
}

QSlider::handle:horizontal {
    background: #ff8c38;
    border: 2px solid #ffd166;
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 8px;
}

QCheckBox {
    spacing: 8px;
    color: #9aa4b8;
    font-size: 12px;
    padding: 2px 0;
}

QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid rgba(255, 255, 255, 50);
    background-color: #0c0d12;
}

QCheckBox::indicator:checked {
    background-color: #2de2e6;
    border-color: #2de2e6;
}

QPushButton#PrimaryButton, QPushButton#PrimaryLargeButton {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #ff8c38, stop:1 #ff5e57);
    color: #ffffff;
    border: none;
    border-radius: 10px;
    padding: 8px 16px;
    font-weight: 700;
    font-size: 13px;
}

QPushButton#PrimaryLargeButton {
    padding: 10px 22px;
    font-size: 14px;
}

QPushButton#PrimaryButton:hover, QPushButton#PrimaryLargeButton:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #ff9d52, stop:1 #ff736d);
}

QPushButton#SecondaryButton {
    background-color: #23293a;
    color: #f3f5f9;
    border: 1px solid rgba(255, 255, 255, 40);
    border-radius: 9px;
    padding: 7px 12px;
    font-weight: 700;
    font-size: 12px;
}

QPushButton#SecondaryButton:hover {
    background-color: #2c3347;
}

QPushButton#MiniButton {
    background-color: #23293a;
    color: #9aa4b8;
    border: 1px solid rgba(255, 255, 255, 40);
    border-radius: 6px;
    padding: 2px 7px;
    font-size: 11px;
    font-weight: 700;
}

QPushButton#MiniButton:hover {
    color: #f3f5f9;
    border-color: #ff8c38;
}

QPushButton#LearnButtonActive {
    background-color: #ffd166;
    color: #111111;
    border: 1px solid #ffd166;
    border-radius: 9px;
    padding: 7px 12px;
    font-weight: 800;
    font-size: 12px;
}

QFrame#HudChip {
    background-color: #0c0d12;
    border: 1px solid rgba(255, 255, 255, 22);
    border-radius: 10px;
    min-width: 72px;
}

QLabel#HudLabel {
    font-size: 10px;
    color: #6c768d;
    letter-spacing: 0.8px;
}

QLabel#HudNum {
    font-family: Consolas, "Courier New", monospace;
    font-weight: 800;
    font-size: 14px;
    color: #f3f5f9;
}

QFrame#LegendItem {
    background-color: rgba(12, 13, 18, 150);
    border-radius: 10px;
}

QFrame#LegendItem:hover {
    background-color: rgba(255, 255, 255, 18);
}

QLabel#KeyCap {
    background-color: #23293a;
    border: 1px solid rgba(255, 255, 255, 45);
    border-radius: 6px;
    padding: 2px 8px;
    font-family: Consolas, "Courier New", monospace;
    font-size: 11px;
    color: #f3f5f9;
}

QLabel#ScoreLabel {
    font-size: 11px;
    letter-spacing: 1.5px;
    color: #6c768d;
}

QLabel#ScoreNumber {
    font-family: Consolas, "Courier New", monospace;
    font-size: 34px;
    font-weight: 900;
    color: #ffd166;
}

QFrame#StatBox {
    background-color: rgba(12, 13, 18, 150);
    border: 1px solid rgba(255, 255, 255, 20);
    border-radius: 10px;
}

QLabel#StatVal {
    font-family: Consolas, "Courier New", monospace;
    font-size: 17px;
    font-weight: 800;
    color: #f3f5f9;
}

QLabel#StatLbl {
    font-size: 11px;
    color: #9aa4b8;
}

QFrame#JudgmentRow {
    background-color: rgba(12, 13, 18, 120);
    border-radius: 7px;
}

QFrame#MappingRow {
    background-color: #1a1e2a;
    border: 1px solid rgba(255, 255, 255, 22);
    border-radius: 10px;
}

QLabel#MappingTitle {
    font-weight: 700;
    font-size: 13px;
    color: #f3f5f9;
}

QFrame#NoteChip {
    background-color: #0c0d12;
    border: 1px solid rgba(255, 255, 255, 40);
    border-radius: 6px;
}

QPushButton#ChipRemoveButton {
    background: transparent;
    border: none;
    color: #ff4d6d;
    font-weight: 800;
    font-size: 13px;
    padding: 0 2px;
}

QScrollArea {
    background: transparent;
    border: none;
}

QScrollArea > QWidget > QWidget {
    background: transparent;
}
"""
