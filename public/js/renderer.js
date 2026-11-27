import { DRUM_LANES } from './patterns.js';

/**
 * Moteur de rendu Canvas haute précision pour les cercles imbriqués rotatifs.
 */
export class OrbitRenderer {
  constructor(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d');
    this.width = 600;
    this.height = 600;
    this.dpr = 1;

    this.particles = [];
    this.shockwaves = [];
    this.floatingJudgments = [];
    this.laneFlash = new Map(); // laneId -> { intensity, color }
    this.hubPulse = 0;

    this._resize();
    window.addEventListener('resize', () => this._resize());
  }

  _resize() {
    const rect = this.canvas.parentElement.getBoundingClientRect();
    const size = Math.max(320, Math.floor(Math.min(rect.width, rect.height)));
    this.dpr = Math.min(window.devicePixelRatio || 1, 2);
    this.width = size;
    this.height = size;
    this.canvas.width = Math.floor(size * this.dpr);
    this.canvas.height = Math.floor(size * this.dpr);
  }

  triggerHitEffect(laneId, color, judgmentLabel, judgmentColor, isPerfectOrGreat) {
    this.laneFlash.set(laneId, { intensity: 1.0, color });

    const laneIndex = DRUM_LANES.findIndex((l) => l.id === laneId);
    const geom = this._getGeometry();
    const radius = geom.laneRadii[laneIndex] ?? geom.outerRadius;
    const hitX = geom.cx;
    const hitY = geom.cy - radius;

    this.shockwaves.push({
      x: hitX,
      y: hitY,
      radius: 10,
      maxRadius: isPerfectOrGreat ? 46 : 32,
      alpha: 0.95,
      color: judgmentColor || color
    });

    if (isPerfectOrGreat) {
      const count = judgmentLabel.includes('PERFECT') ? 16 : 9;
      for (let i = 0; i < count; i++) {
        const angle = (Math.PI * 2 * i) / count + (Math.random() - 0.5) * 0.35;
        const speed = 1.6 + Math.random() * 2.8;
        this.particles.push({
          x: hitX,
          y: hitY,
          vx: Math.cos(angle) * speed,
          vy: Math.sin(angle) * speed,
          life: 1.0,
          size: 2.2 + Math.random() * 2.5,
          color: judgmentColor || color
        });
      }
    }

    if (judgmentLabel) {
      this.floatingJudgments.push({
        text: judgmentLabel,
        x: geom.cx,
        y: geom.cy - geom.outerRadius - 18,
        alpha: 1.0,
        vy: -0.65,
        color: judgmentColor || '#ffffff'
      });
    }
  }

  triggerMissEffect(laneId) {
    const laneIndex = DRUM_LANES.findIndex((l) => l.id === laneId);
    const geom = this._getGeometry();
    const radius = geom.laneRadii[laneIndex] ?? geom.outerRadius;
    this.shockwaves.push({
      x: geom.cx,
      y: geom.cy - radius,
      radius: 8,
      maxRadius: 24,
      alpha: 0.7,
      color: '#ff4d6d'
    });
    this.floatingJudgments.push({
      text: 'RATÉ',
      x: geom.cx,
      y: geom.cy - geom.outerRadius - 16,
      alpha: 0.95,
      vy: -0.5,
      color: '#ff4d6d'
    });
  }

  triggerBeatPulse(isDownbeat) {
    this.hubPulse = isDownbeat ? 1.0 : 0.6;
  }

  _getGeometry() {
    const cx = this.width / 2;
    const cy = this.height / 2 + 6;
    const maxR = Math.min(this.width, this.height) * 0.435;
    const hubRadius = maxR * 0.27;
    const trackSpan = maxR - hubRadius;
    const step = trackSpan / DRUM_LANES.length;
    const laneRadii = DRUM_LANES.map((_, idx) => hubRadius + step * (idx + 0.54));

    return {
      cx,
      cy,
      hubRadius,
      outerRadius: maxR,
      trackWidth: step * 0.78,
      laneRadii
    };
  }

  /**
   * Convertit une phase relative (notePhase - currentPhase) en angle canvas.
   * 12h (haut du cercle) = -Math.PI / 2.
   */
  _phaseDeltaToAngle(delta, clockwise) {
    const topAngle = -Math.PI / 2;
    // Avec rotation horaire : un événement futur (delta > 0) est à gauche de 12h (-delta * 2PI)
    // et se rapproche de 12h en tournant dans le sens horaire quand delta diminue vers 0.
    return clockwise
      ? topAngle - delta * Math.PI * 2
      : topAngle + delta * Math.PI * 2;
  }

  render(state) {
    const {
      currentPhase,
      bpm,
      beatNumber,
      combo,
      isPlaying,
      isCountIn,
      countInValue,
      clockwise,
      notes // tableau des notes actives/visibles pour le cycle courant et voisin
    } = state;

    const ctx = this.ctx;
    ctx.save();
    ctx.scale(this.dpr, this.dpr);
    ctx.clearRect(0, 0, this.width, this.height);

    const geom = this._getGeometry();

    // 1. Halo ambiant sous les cercles
    const bgGlow = ctx.createRadialGradient(
      geom.cx,
      geom.cy,
      geom.hubRadius * 0.5,
      geom.cx,
      geom.cy,
      geom.outerRadius * 1.15
    );
    bgGlow.addColorStop(0, 'rgba(45, 226, 230, 0.08)');
    bgGlow.addColorStop(0.55, 'rgba(255, 140, 56, 0.04)');
    bgGlow.addColorStop(1, 'rgba(0, 0, 0, 0)');
    ctx.fillStyle = bgGlow;
    ctx.beginPath();
    ctx.arc(geom.cx, geom.cy, geom.outerRadius * 1.15, 0, Math.PI * 2);
    ctx.fill();

    // 2. Graduations rotatives des 4 temps (1, 2, 3, 4) et 16 doubles croches
    this._drawRotatingGrid(ctx, geom, currentPhase, clockwise);

    // 3. Cercles imbriqués (un anneau par élément de batterie)
    DRUM_LANES.forEach((lane, idx) => {
      const r = geom.laneRadii[idx];
      const flash = this.laneFlash.get(lane.id);
      const flashIntensity = flash ? flash.intensity : 0;

      // Fond de piste circulaire
      ctx.beginPath();
      ctx.arc(geom.cx, geom.cy, r, 0, Math.PI * 2);
      ctx.strokeStyle = 'rgba(255, 255, 255, 0.065)';
      ctx.lineWidth = geom.trackWidth;
      ctx.stroke();

      // Liseré coloré de la piste
      ctx.beginPath();
      ctx.arc(geom.cx, geom.cy, r, 0, Math.PI * 2);
      ctx.strokeStyle = lane.color;
      ctx.globalAlpha = 0.25 + flashIntensity * 0.65;
      ctx.lineWidth = 2 + flashIntensity * 3.5;
      ctx.stroke();
      ctx.globalAlpha = 1;

      if (flash && flash.intensity > 0.01) {
        flash.intensity *= 0.86;
      } else {
        this.laneFlash.delete(lane.id);
      }
    });

    // 4. Faisceau de frappe en haut (12h)
    this._drawStrikeZone(ctx, geom);

    // 5. Logos des éléments de batterie tournant dans leur cercle respectif
    this._drawPatternNodes(ctx, geom, notes, currentPhase, clockwise);

    // 6. Cible individuelle à 12h sur chaque anneau
    DRUM_LANES.forEach((lane, idx) => {
      const r = geom.laneRadii[idx];
      const flash = this.laneFlash.get(lane.id);
      const boost = flash ? flash.intensity : 0;
      const hitX = geom.cx;
      const hitY = geom.cy - r;

      ctx.save();
      ctx.beginPath();
      ctx.arc(hitX, hitY, 15 + boost * 4, 0, Math.PI * 2);
      ctx.fillStyle = boost > 0.15 ? lane.color : 'rgba(12, 13, 18, 0.78)';
      ctx.fill();
      ctx.lineWidth = 2.4;
      ctx.strokeStyle = lane.color;
      ctx.shadowColor = lane.color;
      ctx.shadowBlur = boost > 0.1 ? 18 : 8;
      ctx.stroke();
      ctx.restore();
    });

    // 7. Moyeu central (Vinyle / Tempo / Combo)
    this._drawCenterHub(ctx, geom, { bpm, beatNumber, combo, isPlaying, isCountIn, countInValue });

    // 8. Effets visuels (ondes de choc, particules, jugements)
    this._updateAndDrawEffects(ctx);

    ctx.restore();
  }

  _drawRotatingGrid(ctx, geom, currentPhase, clockwise) {
    // 16 pas en arrière-plan pour la lisibilité du motif rythmique
    for (let s = 0; s < 16; s++) {
      const stepPhase = s / 16;
      let delta = stepPhase - currentPhase;
      while (delta < -0.5) delta += 1;
      while (delta >= 0.5) delta -= 1;

      const angle = this._phaseDeltaToAngle(delta, clockwise);
      const isBeat = s % 4 === 0;
      const beatNum = Math.floor(s / 4) + 1;

      const inner = geom.hubRadius + 2;
      const outer = geom.outerRadius + (isBeat ? 14 : 5);

      ctx.save();
      ctx.beginPath();
      ctx.moveTo(geom.cx + Math.cos(angle) * inner, geom.cy + Math.sin(angle) * inner);
      ctx.lineTo(geom.cx + Math.cos(angle) * outer, geom.cy + Math.sin(angle) * outer);
      ctx.strokeStyle = isBeat ? 'rgba(255, 255, 255, 0.22)' : 'rgba(255, 255, 255, 0.05)';
      ctx.lineWidth = isBeat ? 1.6 : 1;
      if (!isBeat) ctx.setLineDash([3, 5]);
      ctx.stroke();

      if (isBeat) {
        const labelR = geom.outerRadius + 24;
        const lx = geom.cx + Math.cos(angle) * labelR;
        const ly = geom.cy + Math.sin(angle) * labelR;
        ctx.fillStyle = beatNum === 1 ? '#ffd166' : 'rgba(243, 245, 249, 0.55)';
        ctx.font = '700 12px ui-monospace, monospace';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(String(beatNum), lx, ly);
      }
      ctx.restore();
    }
  }

  _drawStrikeZone(ctx, geom) {
    const x = geom.cx;
    const yTop = geom.cy - geom.outerRadius - 12;
    const yBottom = geom.cy - geom.hubRadius;

    ctx.save();
    // Faisceau vertical lumineux à 12h
    const grad = ctx.createLinearGradient(x - 18, yTop, x + 18, yTop);
    grad.addColorStop(0, 'rgba(255, 209, 102, 0)');
    grad.addColorStop(0.5, 'rgba(255, 209, 102, 0.24)');
    grad.addColorStop(1, 'rgba(255, 209, 102, 0)');

    ctx.fillStyle = grad;
    ctx.fillRect(x - 20, yTop, 40, yBottom - yTop);

    // Ligne centrale précise de frappe
    ctx.beginPath();
    ctx.moveTo(x, yTop - 6);
    ctx.lineTo(x, yBottom);
    ctx.strokeStyle = 'rgba(255, 209, 102, 0.9)';
    ctx.lineWidth = 2.5;
    ctx.shadowColor = '#ffd166';
    ctx.shadowBlur = 12;
    ctx.stroke();

    // Flèche indicateur au sommet
    ctx.fillStyle = '#ffd166';
    ctx.beginPath();
    ctx.moveTo(x, yTop + 4);
    ctx.lineTo(x - 7, yTop - 8);
    ctx.lineTo(x + 7, yTop - 8);
    ctx.closePath();
    ctx.fill();
    ctx.restore();
  }

  _drawPatternNodes(ctx, geom, notes, currentPhase, clockwise) {
    for (const note of notes) {
      const laneIndex = DRUM_LANES.findIndex((l) => l.id === note.laneId);
      if (laneIndex < 0) continue;
      const lane = DRUM_LANES[laneIndex];
      const r = geom.laneRadii[laneIndex];

      // Phase relative dans [-0.5, 0.5) pour placer chaque note sur le cercle
      let delta = note.phase - currentPhase;
      while (delta < -0.5) delta += 1;
      while (delta >= 0.5) delta -= 1;

      const angle = this._phaseDeltaToAngle(delta, clockwise);
      const nx = geom.cx + Math.cos(angle) * r;
      const ny = geom.cy + Math.sin(angle) * r;

      // Proximité du sommet (12h) pour zoom subtil d'anticipation
      const proximity = Math.max(0, 1 - Math.abs(delta) / 0.08);
      const scale = 1 + proximity * 0.22;

      let alpha = 1.0;
      if (note.status === 'hit') {
        alpha = 0.22;
      } else if (note.status === 'missed') {
        alpha = 0.3;
      } else if (delta < -0.04) {
        alpha = 0.65;
      }

      ctx.save();
      ctx.translate(nx, ny);
      ctx.scale(scale, scale);
      ctx.globalAlpha = alpha;

      // Badge circulaire du logo
      const badgeRadius = Math.min(18, geom.trackWidth * 0.42);
      ctx.beginPath();
      ctx.arc(0, 0, badgeRadius, 0, Math.PI * 2);
      ctx.fillStyle = '#10131c';
      ctx.fill();
      ctx.lineWidth = 2.2;
      ctx.strokeStyle = note.status === 'missed' ? '#ff4d6d' : lane.color;
      if (proximity > 0.35 && note.status === 'pending') {
        ctx.shadowColor = lane.color;
        ctx.shadowBlur = 14;
      }
      ctx.stroke();

      // Dessin du logo vectoriel spécifique à l'élément de batterie
      this._drawDrumIcon(ctx, lane.id, badgeRadius * 0.64, note.status === 'missed' ? '#ff4d6d' : lane.color);

      ctx.restore();
    }
  }

  _drawDrumIcon(ctx, laneId, size, color) {
    ctx.save();
    ctx.strokeStyle = color;
    ctx.fillStyle = color;
    ctx.lineWidth = 1.7;
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';

    if (laneId === 'kick') {
      // Logo Grosse Caisse : fût rond + peau + pieds + batte
      ctx.beginPath();
      ctx.arc(0, -1, size * 0.85, 0, Math.PI * 2);
      ctx.stroke();

      ctx.beginPath();
      ctx.arc(0, -1, size * 0.45, 0, Math.PI * 2);
      ctx.globalAlpha *= 0.65;
      ctx.stroke();
      ctx.globalAlpha /= 0.65;

      // Batte au centre/bas + pieds latéraux
      ctx.beginPath();
      ctx.arc(0, 1, size * 0.18, 0, Math.PI * 2);
      ctx.fill();
      ctx.beginPath();
      ctx.moveTo(0, 1);
      ctx.lineTo(0, size * 0.95);
      ctx.moveTo(-size * 0.72, size * 0.55);
      ctx.lineTo(-size * 0.92, size * 0.92);
      ctx.moveTo(size * 0.72, size * 0.55);
      ctx.lineTo(size * 0.92, size * 0.92);
      ctx.stroke();
    } else if (laneId === 'snare') {
      // Logo Caisse Claire : cylindre + baguettes croisées
      const w = size * 0.92;
      const h = size * 0.46;
      ctx.beginPath();
      ctx.ellipse(0, -h * 0.3, w, h * 0.45, 0, 0, Math.PI * 2);
      ctx.stroke();

      ctx.beginPath();
      ctx.moveTo(-w, -h * 0.3);
      ctx.lineTo(-w, h * 0.75);
      ctx.ellipse(0, h * 0.75, w, h * 0.4, 0, 0, Math.PI);
      ctx.lineTo(w, -h * 0.3);
      ctx.stroke();

      // Baguettes croisées au-dessus
      ctx.beginPath();
      ctx.moveTo(-size * 0.85, -size * 0.85);
      ctx.lineTo(size * 0.45, -size * 0.1);
      ctx.moveTo(size * 0.85, -size * 0.85);
      ctx.lineTo(-size * 0.45, -size * 0.1);
      ctx.stroke();
    } else if (laneId === 'hihat') {
      // Logo Charleston Fermé : deux cymbales collées + tige verticale
      ctx.beginPath();
      ctx.moveTo(0, -size * 0.88);
      ctx.lineTo(0, size * 0.92);
      ctx.stroke();

      // Cymbale supérieure et inférieure serrées
      ctx.beginPath();
      ctx.moveTo(-size * 0.95, -1);
      ctx.quadraticCurveTo(0, -size * 0.45, size * 0.95, -1);
      ctx.closePath();
      ctx.fill();

      ctx.beginPath();
      ctx.moveTo(-size * 0.95, 2.5);
      ctx.quadraticCurveTo(0, size * 0.48, size * 0.95, 2.5);
      ctx.stroke();
    } else if (laneId === 'openhh') {
      // Logo Charleston Ouvert : deux cymbales espacées + éclats vibratoires
      ctx.beginPath();
      ctx.moveTo(0, -size * 0.92);
      ctx.lineTo(0, size * 0.95);
      ctx.stroke();

      ctx.beginPath();
      ctx.moveTo(-size * 0.95, -size * 0.25);
      ctx.quadraticCurveTo(0, -size * 0.65, size * 0.95, -size * 0.25);
      ctx.stroke();

      ctx.beginPath();
      ctx.moveTo(-size * 0.95, size * 0.38);
      ctx.quadraticCurveTo(0, size * 0.72, size * 0.95, size * 0.38);
      ctx.stroke();

      // Petits traits d'ouverture / résonance
      ctx.beginPath();
      ctx.moveTo(-size * 1.05, -size * 0.65);
      ctx.lineTo(-size * 0.8, -size * 0.5);
      ctx.moveTo(size * 1.05, -size * 0.65);
      ctx.lineTo(size * 0.8, -size * 0.5);
      ctx.stroke();
    }

    ctx.restore();
  }

  _drawCenterHub(ctx, geom, { bpm, beatNumber, combo, isPlaying, isCountIn, countInValue }) {
    const r = geom.hubRadius * (1 + this.hubPulse * 0.05);
    this.hubPulse *= 0.86;

    ctx.save();
    // Disque vinyle central
    ctx.beginPath();
    ctx.arc(geom.cx, geom.cy, r, 0, Math.PI * 2);
    ctx.fillStyle = '#0e1018';
    ctx.fill();
    ctx.lineWidth = 2.5;
    ctx.strokeStyle = isPlaying ? '#ffd166' : 'rgba(255, 255, 255, 0.2)';
    ctx.stroke();

    // Sillons vinyle subtils
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.05)';
    ctx.lineWidth = 1;
    for (let ring = 0.55; ring <= 0.88; ring += 0.12) {
      ctx.beginPath();
      ctx.arc(geom.cx, geom.cy, r * ring, 0, Math.PI * 2);
      ctx.stroke();
    }

    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';

    if (isCountIn) {
      ctx.fillStyle = '#ffd166';
      ctx.font = `900 ${Math.floor(r * 0.72)}px ui-monospace, monospace`;
      ctx.fillText(String(countInValue), geom.cx, geom.cy - 4);
      ctx.fillStyle = '#9aa4b8';
      ctx.font = '700 10px sans-serif';
      ctx.fillText('PRÊT...', geom.cx, geom.cy + r * 0.48);
    } else if (isPlaying && combo >= 2) {
      ctx.fillStyle = '#2de2e6';
      ctx.font = `900 ${Math.floor(r * 0.56)}px ui-monospace, monospace`;
      ctx.fillText(`${combo}x`, geom.cx, geom.cy - 8);
      ctx.fillStyle = '#9aa4b8';
      ctx.font = '700 10px ui-monospace, monospace';
      ctx.fillText(`TEMPS ${beatNumber} · ${bpm}`, geom.cx, geom.cy + r * 0.42);
    } else {
      ctx.fillStyle = '#f3f5f9';
      ctx.font = `900 ${Math.floor(r * 0.48)}px ui-monospace, monospace`;
      ctx.fillText(String(bpm), geom.cx, geom.cy - 8);
      ctx.fillStyle = '#ff8c38';
      ctx.font = '800 10px sans-serif';
      ctx.fillText(isPlaying ? `TEMPS ${beatNumber}` : 'BPM', geom.cx, geom.cy + r * 0.36);
    }

    ctx.restore();
  }

  _updateAndDrawEffects(ctx) {
    // Ondes de choc
    for (let i = this.shockwaves.length - 1; i >= 0; i--) {
      const sw = this.shockwaves[i];
      sw.radius += (sw.maxRadius - sw.radius) * 0.24;
      sw.alpha -= 0.055;
      if (sw.alpha <= 0.02) {
        this.shockwaves.splice(i, 1);
        continue;
      }
      ctx.save();
      ctx.beginPath();
      ctx.arc(sw.x, sw.y, sw.radius, 0, Math.PI * 2);
      ctx.strokeStyle = sw.color;
      ctx.globalAlpha = sw.alpha;
      ctx.lineWidth = 2.5;
      ctx.stroke();
      ctx.restore();
    }

    // Particules
    for (let i = this.particles.length - 1; i >= 0; i--) {
      const p = this.particles[i];
      p.x += p.vx;
      p.y += p.vy;
      p.vx *= 0.94;
      p.vy *= 0.94;
      p.life -= 0.045;
      if (p.life <= 0) {
        this.particles.splice(i, 1);
        continue;
      }
      ctx.save();
      ctx.globalAlpha = p.life;
      ctx.fillStyle = p.color;
      ctx.beginPath();
      ctx.arc(p.x, p.y, p.size, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    }

    // Jugements flottants
    for (let i = this.floatingJudgments.length - 1; i >= 0; i--) {
      const fj = this.floatingJudgments[i];
      fj.y += fj.vy;
      fj.alpha -= 0.028;
      if (fj.alpha <= 0.02) {
        this.floatingJudgments.splice(i, 1);
        continue;
      }
      ctx.save();
      ctx.globalAlpha = Math.min(1, fj.alpha * 1.2);
      ctx.fillStyle = fj.color;
      ctx.font = '900 15px Inter, sans-serif';
      ctx.textAlign = 'center';
      ctx.shadowColor = 'rgba(0,0,0,0.85)';
      ctx.shadowBlur = 8;
      ctx.fillText(fj.text, fj.x, fj.y);
      ctx.restore();
    }
  }
}
