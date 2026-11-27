"""Moteur de rendu vectoriel QPainter haute précision pour les cercles imbriqués rotatifs."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
    QLinearGradient,
)
from PySide6.QtWidgets import QSizePolicy, QWidget

from .patterns import DRUM_LANES, LANE_INDEX_BY_ID


@dataclass
class _Particle:
    x: float
    y: float
    vx: float
    vy: float
    life: float
    size: float
    color: str


@dataclass
class _Shockwave:
    x: float
    y: float
    radius: float
    max_radius: float
    alpha: float
    color: str


@dataclass
class _FloatingJudgment:
    text: str
    x: float
    y: float
    alpha: float
    vy: float
    color: str


@dataclass
class _Geometry:
    cx: float
    cy: float
    hub_radius: float
    outer_radius: float
    track_width: float
    lane_radii: List[float]


class OrbitWidget(QWidget):
    """Canvas circulaire rotatif pour les 4 éléments Boom Bap (12h en haut)."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(380, 380)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self._particles: List[_Particle] = []
        self._shockwaves: List[_Shockwave] = []
        self._floating_judgments: List[_FloatingJudgment] = []
        self._lane_flash: Dict[str, Dict[str, Any]] = {}
        self._hub_pulse: float = 0.0

        self._state: Dict[str, Any] = {
            "current_phase": 0.0,
            "bpm": 90,
            "beat_number": 1,
            "combo": 0,
            "is_playing": False,
            "is_count_in": False,
            "count_in_value": 4,
            "clockwise": True,
            "notes": [],
        }

    def set_render_state(self, state: Dict[str, Any]) -> None:
        self._state = state
        self.update()

    def _get_geometry(self) -> _Geometry:
        w = float(self.width())
        h = float(self.height())
        size = max(320.0, min(w, h))
        cx = w / 2.0
        cy = h / 2.0 + 6.0
        max_r = size * 0.435
        hub_radius = max_r * 0.27
        track_span = max_r - hub_radius
        step = track_span / len(DRUM_LANES)
        lane_radii = [hub_radius + step * (idx + 0.54) for idx in range(len(DRUM_LANES))]
        return _Geometry(
            cx=cx,
            cy=cy,
            hub_radius=hub_radius,
            outer_radius=max_r,
            track_width=step * 0.78,
            lane_radii=lane_radii,
        )

    def trigger_hit_effect(
        self,
        lane_id: str,
        color: str,
        judgment_label: str,
        judgment_color: str,
        is_perfect_or_great: bool,
    ) -> None:
        self._lane_flash[lane_id] = {"intensity": 1.0, "color": color}

        lane_idx = LANE_INDEX_BY_ID.get(lane_id, len(DRUM_LANES) - 1)
        geom = self._get_geometry()
        radius = geom.lane_radii[lane_idx]
        hit_x = geom.cx
        hit_y = geom.cy - radius

        self._shockwaves.append(
            _Shockwave(
                x=hit_x,
                y=hit_y,
                radius=10.0,
                max_radius=46.0 if is_perfect_or_great else 32.0,
                alpha=0.95,
                color=judgment_color or color,
            )
        )

        if is_perfect_or_great:
            count = 16 if "PERFECT" in judgment_label else 9
            for i in range(count):
                angle = (math.pi * 2.0 * i) / count + (random.random() - 0.5) * 0.35
                speed = 1.6 + random.random() * 2.8
                self._particles.append(
                    _Particle(
                        x=hit_x,
                        y=hit_y,
                        vx=math.cos(angle) * speed,
                        vy=math.sin(angle) * speed,
                        life=1.0,
                        size=2.2 + random.random() * 2.5,
                        color=judgment_color or color,
                    )
                )

        if judgment_label:
            self._floating_judgments.append(
                _FloatingJudgment(
                    text=judgment_label,
                    x=geom.cx,
                    y=geom.cy - geom.outer_radius - 18.0,
                    alpha=1.0,
                    vy=-0.65,
                    color=judgment_color or "#ffffff",
                )
            )

    def trigger_miss_effect(self, lane_id: str) -> None:
        lane_idx = LANE_INDEX_BY_ID.get(lane_id, len(DRUM_LANES) - 1)
        geom = self._get_geometry()
        radius = geom.lane_radii[lane_idx]
        self._shockwaves.append(
            _Shockwave(
                x=geom.cx,
                y=geom.cy - radius,
                radius=8.0,
                max_radius=24.0,
                alpha=0.7,
                color="#ff4d6d",
            )
        )
        self._floating_judgments.append(
            _FloatingJudgment(
                text="RATÉ",
                x=geom.cx,
                y=geom.cy - geom.outer_radius - 16.0,
                alpha=0.95,
                vy=-0.5,
                color="#ff4d6d",
            )
        )

    def trigger_beat_pulse(self, is_downbeat: bool) -> None:
        self._hub_pulse = 1.0 if is_downbeat else 0.6

    @staticmethod
    def _phase_delta_to_angle(delta: float, clockwise: bool) -> float:
        top_angle = -math.pi / 2.0
        return (
            top_angle - delta * math.pi * 2.0
            if clockwise
            else top_angle + delta * math.pi * 2.0
        )

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        # Fond de carte arrondi façon .canvas-wrapper
        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        bg_grad = QRadialGradient(rect.center(), max(rect.width(), rect.height()) * 0.55)
        bg_grad.setColorAt(0.0, QColor(35, 41, 58, 145))
        bg_grad.setColorAt(0.72, QColor(12, 13, 18, 225))
        bg_grad.setColorAt(1.0, QColor(11, 12, 17, 240))
        painter.setBrush(QBrush(bg_grad))
        painter.setPen(QPen(QColor(255, 255, 255, 22), 1.0))
        painter.drawRoundedRect(rect, 20.0, 20.0)

        geom = self._get_geometry()
        state = self._state
        current_phase = float(state.get("current_phase", 0.0))
        clockwise = bool(state.get("clockwise", True))

        # 1. Halo ambiant sous les cercles
        ambient = QRadialGradient(QPointF(geom.cx, geom.cy), geom.outer_radius * 1.15)
        ambient.setColorAt(0.0, QColor(45, 226, 230, 22))
        ambient.setColorAt(0.55, QColor(255, 140, 56, 12))
        ambient.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(ambient))
        painter.drawEllipse(
            QPointF(geom.cx, geom.cy),
            geom.outer_radius * 1.15,
            geom.outer_radius * 1.15,
        )

        # 2. Graduations rotatives
        self._draw_rotating_grid(painter, geom, current_phase, clockwise)

        # 3. Cercles imbriqués
        for idx, lane in enumerate(DRUM_LANES):
            r = geom.lane_radii[idx]
            flash = self._lane_flash.get(lane.id)
            flash_intensity = float(flash["intensity"]) if flash else 0.0

            # Fond de piste
            track_pen = QPen(QColor(255, 255, 255, 17), geom.track_width)
            track_pen.setCapStyle(Qt.PenCapStyle.FlatCap)
            painter.setPen(track_pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(geom.cx, geom.cy), r, r)

            # Liseré coloré
            c = QColor(lane.color)
            c.setAlphaF(min(1.0, 0.25 + flash_intensity * 0.65))
            rim_pen = QPen(c, 2.0 + flash_intensity * 3.5)
            painter.setPen(rim_pen)
            painter.drawEllipse(QPointF(geom.cx, geom.cy), r, r)

            if flash and flash["intensity"] > 0.01:
                flash["intensity"] *= 0.86
            elif lane.id in self._lane_flash:
                del self._lane_flash[lane.id]

        # 4. Zone de frappe à 12h
        self._draw_strike_zone(painter, geom)

        # 5. Notes / logos tournants
        self._draw_pattern_nodes(
            painter, geom, state.get("notes", []), current_phase, clockwise
        )

        # 6. Cibles individuelles à 12h sur chaque anneau
        for idx, lane in enumerate(DRUM_LANES):
            r = geom.lane_radii[idx]
            flash = self._lane_flash.get(lane.id)
            boost = float(flash["intensity"]) if flash else 0.0
            hit_x = geom.cx
            hit_y = geom.cy - r
            rad = 15.0 + boost * 4.0

            lane_c = QColor(lane.color)
            if boost > 0.1:
                glow = QColor(lane.color)
                glow.setAlphaF(min(0.45, boost * 0.45))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(glow)
                painter.drawEllipse(QPointF(hit_x, hit_y), rad + 6.0, rad + 6.0)

            fill = lane_c if boost > 0.15 else QColor(12, 13, 18, 200)
            painter.setBrush(fill)
            painter.setPen(QPen(lane_c, 2.4))
            painter.drawEllipse(QPointF(hit_x, hit_y), rad, rad)

        # 7. Moyeu central vinyle
        self._draw_center_hub(painter, geom, state)

        # 8. Ondes de choc, particules, jugements
        self._update_and_draw_effects(painter)

        painter.end()

    def _draw_rotating_grid(
        self,
        painter: QPainter,
        geom: _Geometry,
        current_phase: float,
        clockwise: bool,
    ) -> None:
        beat_font = QFont("Consolas", 10, QFont.Weight.Bold)
        for s in range(16):
            step_phase = s / 16.0
            delta = step_phase - current_phase
            while delta < -0.5:
                delta += 1.0
            while delta >= 0.5:
                delta -= 1.0

            angle = self._phase_delta_to_angle(delta, clockwise)
            is_beat = (s % 4) == 0
            beat_num = (s // 4) + 1

            inner = geom.hub_radius + 2.0
            outer = geom.outer_radius + (14.0 if is_beat else 5.0)
            cos_a = math.cos(angle)
            sin_a = math.sin(angle)

            if is_beat:
                pen = QPen(QColor(255, 255, 255, 56), 1.6)
            else:
                pen = QPen(QColor(255, 255, 255, 14), 1.0, Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.drawLine(
                QPointF(geom.cx + cos_a * inner, geom.cy + sin_a * inner),
                QPointF(geom.cx + cos_a * outer, geom.cy + sin_a * outer),
            )

            if is_beat:
                label_r = geom.outer_radius + 24.0
                lx = geom.cx + cos_a * label_r
                ly = geom.cy + sin_a * label_r
                painter.setFont(beat_font)
                painter.setPen(
                    QColor("#ffd166") if beat_num == 1 else QColor(243, 245, 249, 140)
                )
                painter.drawText(
                    QRectF(lx - 14, ly - 10, 28, 20),
                    Qt.AlignmentFlag.AlignCenter,
                    str(beat_num),
                )

    def _draw_strike_zone(self, painter: QPainter, geom: _Geometry) -> None:
        x = geom.cx
        y_top = geom.cy - geom.outer_radius - 12.0
        y_bottom = geom.cy - geom.hub_radius

        grad = QLinearGradient(x - 18.0, y_top, x + 18.0, y_top)
        grad.setColorAt(0.0, QColor(255, 209, 102, 0))
        grad.setColorAt(0.5, QColor(255, 209, 102, 62))
        grad.setColorAt(1.0, QColor(255, 209, 102, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(grad))
        painter.drawRect(QRectF(x - 20.0, y_top, 40.0, y_bottom - y_top))

        # Halo doux autour du trait doré
        painter.setPen(QPen(QColor(255, 209, 102, 70), 6.0))
        painter.drawLine(QPointF(x, y_top - 4.0), QPointF(x, y_bottom))

        painter.setPen(QPen(QColor(255, 209, 102, 230), 2.5))
        painter.drawLine(QPointF(x, y_top - 6.0), QPointF(x, y_bottom))

        arrow = QPainterPath()
        arrow.moveTo(x, y_top + 4.0)
        arrow.lineTo(x - 7.0, y_top - 8.0)
        arrow.lineTo(x + 7.0, y_top - 8.0)
        arrow.closeSubpath()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#ffd166"))
        painter.drawPath(arrow)

    def _draw_pattern_nodes(
        self,
        painter: QPainter,
        geom: _Geometry,
        notes: List[Dict[str, Any]],
        current_phase: float,
        clockwise: bool,
    ) -> None:
        badge_radius = min(18.0, geom.track_width * 0.42)
        for note in notes:
            lane_id = note["lane_id"]
            lane_idx = LANE_INDEX_BY_ID.get(lane_id, -1)
            if lane_idx < 0:
                continue
            lane = DRUM_LANES[lane_idx]
            r = geom.lane_radii[lane_idx]

            delta = float(note["phase"]) - current_phase
            while delta < -0.5:
                delta += 1.0
            while delta >= 0.5:
                delta -= 1.0

            angle = self._phase_delta_to_angle(delta, clockwise)
            nx = geom.cx + math.cos(angle) * r
            ny = geom.cy + math.sin(angle) * r

            proximity = max(0.0, 1.0 - abs(delta) / 0.08)
            scale = 1.0 + proximity * 0.22

            status = note.get("status", "pending")
            alpha = 1.0
            if status == "hit":
                alpha = 0.22
            elif status == "missed":
                alpha = 0.30
            elif delta < -0.04:
                alpha = 0.65

            painter.save()
            painter.translate(nx, ny)
            painter.scale(scale, scale)
            painter.setOpacity(alpha)

            stroke_hex = "#ff4d6d" if status == "missed" else lane.color
            stroke_color = QColor(stroke_hex)

            if proximity > 0.35 and status == "pending":
                glow_c = QColor(lane.color)
                glow_c.setAlphaF(0.35 * proximity)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(glow_c)
                painter.drawEllipse(QPointF(0, 0), badge_radius + 5.0, badge_radius + 5.0)

            painter.setBrush(QColor("#10131c"))
            painter.setPen(QPen(stroke_color, 2.2))
            painter.drawEllipse(QPointF(0, 0), badge_radius, badge_radius)

            self._draw_drum_icon(painter, lane.id, badge_radius * 0.64, stroke_color, alpha)
            painter.restore()

    def _draw_drum_icon(
        self,
        painter: QPainter,
        lane_id: str,
        size: float,
        color: QColor,
        base_opacity: float,
    ) -> None:
        pen = QPen(color, 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)

        if lane_id == "kick":
            painter.drawEllipse(QPointF(0.0, -1.0), size * 0.85, size * 0.85)
            painter.setOpacity(base_opacity * 0.65)
            painter.drawEllipse(QPointF(0.0, -1.0), size * 0.45, size * 0.45)
            painter.setOpacity(base_opacity)

            painter.setBrush(color)
            painter.drawEllipse(QPointF(0.0, 1.0), size * 0.18, size * 0.18)
            painter.setBrush(Qt.BrushStyle.NoBrush)

            painter.drawLine(QPointF(0.0, 1.0), QPointF(0.0, size * 0.95))
            painter.drawLine(QPointF(-size * 0.72, size * 0.55), QPointF(-size * 0.92, size * 0.92))
            painter.drawLine(QPointF(size * 0.72, size * 0.55), QPointF(size * 0.92, size * 0.92))

        elif lane_id == "snare":
            w = size * 0.92
            h = size * 0.46
            painter.drawEllipse(QPointF(0.0, -h * 0.3), w, h * 0.45)

            body = QPainterPath()
            body.moveTo(-w, -h * 0.3)
            body.lineTo(-w, h * 0.75)
            body.arcTo(QRectF(-w, h * 0.35, w * 2.0, h * 0.8), 180.0, 180.0)
            body.lineTo(w, -h * 0.3)
            painter.drawPath(body)

            painter.drawLine(QPointF(-size * 0.85, -size * 0.85), QPointF(size * 0.45, -size * 0.1))
            painter.drawLine(QPointF(size * 0.85, -size * 0.85), QPointF(-size * 0.45, -size * 0.1))

        elif lane_id == "hihat":
            painter.drawLine(QPointF(0.0, -size * 0.88), QPointF(0.0, size * 0.92))

            top_cymbal = QPainterPath()
            top_cymbal.moveTo(-size * 0.95, -1.0)
            top_cymbal.quadTo(0.0, -size * 0.45, size * 0.95, -1.0)
            top_cymbal.closeSubpath()
            painter.setBrush(color)
            painter.drawPath(top_cymbal)
            painter.setBrush(Qt.BrushStyle.NoBrush)

            bot_cymbal = QPainterPath()
            bot_cymbal.moveTo(-size * 0.95, 2.5)
            bot_cymbal.quadTo(0.0, size * 0.48, size * 0.95, 2.5)
            painter.drawPath(bot_cymbal)

        elif lane_id == "openhh":
            painter.drawLine(QPointF(0.0, -size * 0.92), QPointF(0.0, size * 0.95))

            top_cymbal = QPainterPath()
            top_cymbal.moveTo(-size * 0.95, -size * 0.25)
            top_cymbal.quadTo(0.0, -size * 0.65, size * 0.95, -size * 0.25)
            painter.drawPath(top_cymbal)

            bot_cymbal = QPainterPath()
            bot_cymbal.moveTo(-size * 0.95, size * 0.38)
            bot_cymbal.quadTo(0.0, size * 0.72, size * 0.95, size * 0.38)
            painter.drawPath(bot_cymbal)

            painter.drawLine(QPointF(-size * 1.05, -size * 0.65), QPointF(-size * 0.8, -size * 0.5))
            painter.drawLine(QPointF(size * 1.05, -size * 0.65), QPointF(size * 0.8, -size * 0.5))

    def _draw_center_hub(
        self, painter: QPainter, geom: _Geometry, state: Dict[str, Any]
    ) -> None:
        r = geom.hub_radius * (1.0 + self._hub_pulse * 0.05)
        self._hub_pulse *= 0.86

        is_playing = bool(state.get("is_playing", False))
        is_count_in = bool(state.get("is_count_in", False))
        count_in_value = int(state.get("count_in_value", 4))
        combo = int(state.get("combo", 0))
        beat_number = int(state.get("beat_number", 1))
        bpm = int(state.get("bpm", 90))

        painter.setBrush(QColor("#0e1018"))
        painter.setPen(
            QPen(QColor("#ffd166") if is_playing else QColor(255, 255, 255, 52), 2.5)
        )
        painter.drawEllipse(QPointF(geom.cx, geom.cy), r, r)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 14), 1.0))
        for ring in (0.55, 0.67, 0.79, 0.88):
            painter.drawEllipse(QPointF(geom.cx, geom.cy), r * ring, r * ring)

        if is_count_in:
            big_font = QFont("Consolas", max(16, int(r * 0.55)), QFont.Weight.Black)
            painter.setFont(big_font)
            painter.setPen(QColor("#ffd166"))
            painter.drawText(
                QRectF(geom.cx - r, geom.cy - r * 0.55, r * 2.0, r * 0.85),
                Qt.AlignmentFlag.AlignCenter,
                str(count_in_value),
            )
            sub_font = QFont("Segoe UI", 8, QFont.Weight.Bold)
            painter.setFont(sub_font)
            painter.setPen(QColor("#9aa4b8"))
            painter.drawText(
                QRectF(geom.cx - r, geom.cy + r * 0.25, r * 2.0, r * 0.45),
                Qt.AlignmentFlag.AlignCenter,
                "PRÊT...",
            )
        elif is_playing and combo >= 2:
            big_font = QFont("Consolas", max(14, int(r * 0.42)), QFont.Weight.Black)
            painter.setFont(big_font)
            painter.setPen(QColor("#2de2e6"))
            painter.drawText(
                QRectF(geom.cx - r, geom.cy - r * 0.55, r * 2.0, r * 0.8),
                Qt.AlignmentFlag.AlignCenter,
                f"{combo}x",
            )
            sub_font = QFont("Consolas", 8, QFont.Weight.Bold)
            painter.setFont(sub_font)
            painter.setPen(QColor("#9aa4b8"))
            painter.drawText(
                QRectF(geom.cx - r, geom.cy + r * 0.22, r * 2.0, r * 0.45),
                Qt.AlignmentFlag.AlignCenter,
                f"TEMPS {beat_number} · {bpm}",
            )
        else:
            big_font = QFont("Consolas", max(14, int(r * 0.38)), QFont.Weight.Black)
            painter.setFont(big_font)
            painter.setPen(QColor("#f3f5f9"))
            painter.drawText(
                QRectF(geom.cx - r, geom.cy - r * 0.55, r * 2.0, r * 0.8),
                Qt.AlignmentFlag.AlignCenter,
                str(bpm),
            )
            sub_font = QFont("Segoe UI", 8, QFont.Weight.ExtraBold)
            painter.setFont(sub_font)
            painter.setPen(QColor("#ff8c38"))
            painter.drawText(
                QRectF(geom.cx - r, geom.cy + r * 0.2, r * 2.0, r * 0.45),
                Qt.AlignmentFlag.AlignCenter,
                f"TEMPS {beat_number}" if is_playing else "BPM",
            )

    def _update_and_draw_effects(self, painter: QPainter) -> None:
        # Ondes de choc
        kept_sw: List[_Shockwave] = []
        for sw in self._shockwaves:
            sw.radius += (sw.max_radius - sw.radius) * 0.24
            sw.alpha -= 0.055
            if sw.alpha > 0.02:
                kept_sw.append(sw)
                c = QColor(sw.color)
                c.setAlphaF(max(0.0, min(1.0, sw.alpha)))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(c, 2.5))
                painter.drawEllipse(QPointF(sw.x, sw.y), sw.radius, sw.radius)
        self._shockwaves = kept_sw

        # Particules
        kept_p: List[_Particle] = []
        for p in self._particles:
            p.x += p.vx
            p.y += p.vy
            p.vx *= 0.94
            p.vy *= 0.94
            p.life -= 0.045
            if p.life > 0.0:
                kept_p.append(p)
                c = QColor(p.color)
                c.setAlphaF(max(0.0, min(1.0, p.life)))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(c)
                painter.drawEllipse(QPointF(p.x, p.y), p.size, p.size)
        self._particles = kept_p

        # Jugements flottants
        j_font = QFont("Segoe UI", 12, QFont.Weight.Black)
        painter.setFont(j_font)
        kept_fj: List[_FloatingJudgment] = []
        for fj in self._floating_judgments:
            fj.y += fj.vy
            fj.alpha -= 0.028
            if fj.alpha > 0.02:
                kept_fj.append(fj)
                alpha = min(1.0, fj.alpha * 1.2)
                shadow_c = QColor(0, 0, 0, int(215 * alpha))
                painter.setPen(shadow_c)
                painter.drawText(
                    QRectF(fj.x - 110 + 1, fj.y - 14 + 1, 220, 28),
                    Qt.AlignmentFlag.AlignCenter,
                    fj.text,
                )
                c = QColor(fj.color)
                c.setAlphaF(alpha)
                painter.setPen(c)
                painter.drawText(
                    QRectF(fj.x - 110, fj.y - 14, 220, 28),
                    Qt.AlignmentFlag.AlignCenter,
                    fj.text,
                )
        self._floating_judgments = kept_fj
