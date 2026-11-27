"""Définition des pistes de batterie, patterns Boom Bap et calcul du swing MPC."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class DrumLane:
    id: str
    name: str
    short_name: str
    color: str
    glow_color: str
    key_label: str
    qt_key: str


@dataclass(frozen=True)
class DrumPattern:
    id: str
    name: str
    difficulty: str
    default_bpm: int
    default_swing: int
    description: str
    steps: Dict[str, List[int]]


@dataclass(frozen=True)
class PatternEvent:
    lane_id: str
    step: int
    phase: float


# Ordre intérieur -> extérieur identique à la version web
DRUM_LANES: List[DrumLane] = [
    DrumLane(
        id="kick",
        name="Grosse Caisse",
        short_name="KICK",
        color="#ff8c38",
        glow_color="rgba(255, 140, 56, 115)",
        key_label="Espace",
        qt_key="Space",
    ),
    DrumLane(
        id="snare",
        name="Caisse Claire",
        short_name="SNARE",
        color="#2de2e6",
        glow_color="rgba(45, 226, 230, 115)",
        key_label="F",
        qt_key="F",
    ),
    DrumLane(
        id="hihat",
        name="Charleston Fermé",
        short_name="HI-HAT",
        color="#38e58c",
        glow_color="rgba(56, 229, 140, 115)",
        key_label="J",
        qt_key="J",
    ),
    DrumLane(
        id="openhh",
        name="Charleston Ouvert",
        short_name="OPEN HH",
        color="#b967ff",
        glow_color="rgba(185, 103, 255, 115)",
        key_label="K",
        qt_key="K",
    ),
]

LANE_BY_ID: Dict[str, DrumLane] = {lane.id: lane for lane in DRUM_LANES}
LANE_INDEX_BY_ID: Dict[str, int] = {lane.id: idx for idx, lane in enumerate(DRUM_LANES)}


BOOM_BAP_PATTERNS: List[DrumPattern] = [
    DrumPattern(
        id="classic-90s",
        name="Boom Bap Classique (90s)",
        difficulty="Intermédiaire",
        default_bpm=90,
        default_swing=56,
        description=(
            "Le groove signature des années 90 : kick syncopé avant le 3e temps, "
            "caisse claire sèche sur 2 et 4, charleston en croches avec ouverture sur le 4&."
        ),
        steps={
            "kick": [0, 3, 7, 8, 10],
            "snare": [4, 12],
            "hihat": [0, 2, 4, 6, 8, 10, 12],
            "openhh": [14],
        },
    ),
    DrumPattern(
        id="warmup-pocket",
        name="Échauffement Boom Bap",
        difficulty="Débutant",
        default_bpm=90,
        default_swing=54,
        description=(
            "Idéal pour se caler dans le pocket à 90 BPM : kick solide, backbeat sur 2 et 4 "
            "et charleston régulier à la croche."
        ),
        steps={
            "kick": [0, 8, 10],
            "snare": [4, 12],
            "hihat": [0, 2, 4, 6, 8, 10, 12, 14],
            "openhh": [],
        },
    ),
    DrumPattern(
        id="premier-bounce",
        name="Queensbridge Bounce",
        difficulty="Intermédiaire",
        default_bpm=90,
        default_swing=57,
        description=(
            "Inspiré DJ Premier : double croche de kick en rebond, caisse claire lourde "
            "et tension rythmique en fin de mesure."
        ),
        steps={
            "kick": [0, 3, 8, 11, 14],
            "snare": [4, 12],
            "hihat": [0, 2, 4, 6, 8, 10, 12, 14],
            "openhh": [6],
        },
    ),
    DrumPattern(
        id="dilla-swing",
        name="Detroit Swing & Turnaround",
        difficulty="Avancé",
        default_bpm=90,
        default_swing=60,
        description=(
            "Groove très swingué façon MPC3000 avec kick décalé, note fantôme de caisse claire "
            "en fin de mesure et charleston ouvert."
        ),
        steps={
            "kick": [0, 6, 9, 14],
            "snare": [4, 12, 15],
            "hihat": [0, 2, 4, 6, 8, 10, 12],
            "openhh": [14],
        },
    ),
    DrumPattern(
        id="ny-double-hat",
        name="NY State 16th Hats",
        difficulty="Avancé",
        default_bpm=90,
        default_swing=55,
        description=(
            "Charlestons en doubles croches roulées façon SP-1200 et placements de grosse caisse incisifs."
        ),
        steps={
            "kick": [0, 2, 7, 10, 13],
            "snare": [4, 12],
            "hihat": [0, 1, 2, 4, 6, 8, 9, 10, 12, 14],
            "openhh": [15],
        },
    ),
]


def get_swung_step_phase(step_index: int, swing_pct: int = 56) -> float:
    """Retourne la phase normalisée [0, 1) d'un pas (0..15) dans la mesure selon le swing MPC."""
    clamped_swing = max(50, min(66, swing_pct))
    pair_index = step_index // 2
    is_odd_sixteenth = (step_index % 2) == 1
    pair_start_phase = pair_index / 8.0

    if not is_odd_sixteenth:
        return pair_start_phase

    eighth_span = 1.0 / 8.0
    return pair_start_phase + eighth_span * (clamped_swing / 100.0)


def build_pattern_events(pattern: DrumPattern, swing_pct: int) -> List[PatternEvent]:
    """Construit la liste triée des événements d'une mesure pour un pattern donné."""
    events: List[PatternEvent] = []
    for lane in DRUM_LANES:
        for step in pattern.steps.get(lane.id, []):
            events.append(
                PatternEvent(
                    lane_id=lane.id,
                    step=step,
                    phase=get_swung_step_phase(step, swing_pct),
                )
            )
    events.sort(key=lambda ev: ev.phase)
    return events
