import { DRUM_LANES, BOOM_BAP_PATTERNS, buildPatternEvents } from './patterns.js';
import { BoomBapAudio } from './audio.js';
import { MidiManager } from './midi.js';
import { OrbitRenderer } from './renderer.js';

const TIMING_WINDOWS = {
  PERFECT: 35,
  GREAT: 75,
  OK: 115
};

class BoomBapGame {
  constructor() {
    this.audio = new BoomBapAudio();
    this.renderer = new OrbitRenderer(document.getElementById('orbitCanvas'));

    this.selectedPattern = BOOM_BAP_PATTERNS[0];
    this.bpm = this.selectedPattern.defaultBpm;
    this.swingPct = this.selectedPattern.defaultSwing;
    this.offsetMs = 0;
    this.countInEnabled = true;
    this.guideAudioEnabled = true;
    this.clockwise = true;

    this.isPlaying = false;
    this.zeroTimeMs = 0; // Instant exact de Bar 0, temps 1
    this.lastBeatTriggered = null; // clef "bar:beat"

    this.patternEvents = buildPatternEvents(this.selectedPattern, this.swingPct);
    this.noteInstances = new Map(); // "bar:laneId:step" -> instance
    this.generatedMaxBar = -1;

    this.stats = this._createInitialStats();

    this.midi = new MidiManager({
      onDrumHit: (laneId, velocity, hitTimeMs) => this.handleDrumHit(laneId, velocity, hitTimeMs),
      onStatusChange: (status) => this._updateMidiStatusUI(status),
      onRawMidi: (info) => this._updateMidiMonitor(info),
      onLearnCaptured: (laneId, note) => this._onMidiLearnCaptured(laneId, note)
    });

    this._cacheElements();
    this._bindEvents();
    this._populatePatterns();
    this._renderLegend();
    this._updateAllStatsUI();

    this.midi.init();
    requestAnimationFrame(() => this._loop());
  }

  _createInitialStats() {
    return {
      score: 0,
      combo: 0,
      maxCombo: 0,
      perfect: 0,
      great: 0,
      ok: 0,
      miss: 0,
      recentDeltas: [] // derniers écarts en ms (négatif = tôt, positif = tard)
    };
  }

  _cacheElements() {
    this.el = {
      midiDot: document.getElementById('midiDot'),
      midiStatusText: document.getElementById('midiStatusText'),
      midiInputSelect: document.getElementById('midiInputSelect'),
      btnMidiConfig: document.getElementById('btnMidiConfig'),
      lastMidiMonitor: document.getElementById('lastMidiMonitor'),

      patternSelect: document.getElementById('patternSelect'),
      patternDifficulty: document.getElementById('patternDifficulty'),
      patternDescription: document.getElementById('patternDescription'),
      bpmSlider: document.getElementById('bpmSlider'),
      bpmValue: document.getElementById('bpmValue'),
      btnResetBpm: document.getElementById('btnResetBpm'),
      swingSlider: document.getElementById('swingSlider'),
      swingValue: document.getElementById('swingValue'),
      offsetSlider: document.getElementById('offsetSlider'),
      offsetValue: document.getElementById('offsetValue'),

      toggleMetronome: document.getElementById('toggleMetronome'),
      toggleCountIn: document.getElementById('toggleCountIn'),
      toggleKitAudio: document.getElementById('toggleKitAudio'),
      toggleGuideAudio: document.getElementById('toggleGuideAudio'),
      toggleBacking: document.getElementById('toggleBacking'),
      toggleClockwise: document.getElementById('toggleClockwise'),
      laneLegend: document.getElementById('laneLegend'),

      btnPlayPause: document.getElementById('btnPlayPause'),
      btnStop: document.getElementById('btnStop'),
      hudBar: document.getElementById('hudBar'),
      hudBeat: document.getElementById('hudBeat'),

      statScore: document.getElementById('statScore'),
      statCombo: document.getElementById('statCombo'),
      statMaxCombo: document.getElementById('statMaxCombo'),
      statAccuracy: document.getElementById('statAccuracy'),
      statMultiplier: document.getElementById('statMultiplier'),
      rankBadge: document.getElementById('rankBadge'),
      timingNeedle: document.getElementById('timingNeedle'),
      timingAvgText: document.getElementById('timingAvgText'),

      countPerfect: document.getElementById('countPerfect'),
      countGreat: document.getElementById('countGreat'),
      countOk: document.getElementById('countOk'),
      countMiss: document.getElementById('countMiss'),

      midiModal: document.getElementById('midiModal'),
      midiModalBackdrop: document.getElementById('midiModalBackdrop'),
      btnCloseModal: document.getElementById('btnCloseModal'),
      btnDoneModal: document.getElementById('btnDoneModal'),
      midiMappingRows: document.getElementById('midiMappingRows'),
      modalLearnStatus: document.getElementById('modalLearnStatus')
    };
  }

  _bindEvents() {
    this.el.btnPlayPause.addEventListener('click', () => {
      this.audio.ensureContext();
      if (this.isPlaying) {
        this.stopGame(false);
      } else {
        this.startGame();
      }
    });

    this.el.btnStop.addEventListener('click', () => {
      this.stopGame(true);
    });

    this.el.patternSelect.addEventListener('change', (e) => {
      const found = BOOM_BAP_PATTERNS.find((p) => p.id === e.target.value);
      if (found) {
        this.selectedPattern = found;
        this.swingPct = found.defaultSwing;
        this.el.swingSlider.value = String(this.swingPct);
        this.el.swingValue.textContent = `${this.swingPct}%`;
        this._updatePatternMeta();
        this._rebuildPattern();
      }
    });

    this.el.bpmSlider.addEventListener('input', (e) => {
      this._setBpm(Number(e.target.value));
    });

    this.el.btnResetBpm.addEventListener('click', () => {
      this._setBpm(90);
    });

    this.el.swingSlider.addEventListener('input', (e) => {
      this.swingPct = Number(e.target.value);
      this.el.swingValue.textContent = `${this.swingPct}%`;
      this._rebuildPattern();
    });

    this.el.offsetSlider.addEventListener('input', (e) => {
      this.offsetMs = Number(e.target.value);
      const sign = this.offsetMs > 0 ? '+' : '';
      this.el.offsetValue.textContent = `${sign}${this.offsetMs} ms`;
    });

    this.el.toggleMetronome.addEventListener('change', (e) => {
      this.audio.metronomeEnabled = e.target.checked;
    });
    this.el.toggleCountIn.addEventListener('change', (e) => {
      this.countInEnabled = e.target.checked;
    });
    this.el.toggleKitAudio.addEventListener('change', (e) => {
      this.audio.kitEnabled = e.target.checked;
    });
    this.el.toggleGuideAudio.addEventListener('change', (e) => {
      this.guideAudioEnabled = e.target.checked;
    });
    this.el.toggleBacking.addEventListener('change', (e) => {
      this.audio.backingEnabled = e.target.checked;
    });
    this.el.toggleClockwise.addEventListener('change', (e) => {
      this.clockwise = e.target.checked;
    });

    this.el.midiInputSelect.addEventListener('change', (e) => {
      this.midi.setSelectedInput(e.target.value);
    });

    // Modal MIDI config
    this.el.btnMidiConfig.addEventListener('click', () => this._openMidiModal());
    this.el.btnCloseModal.addEventListener('click', () => this._closeMidiModal());
    this.el.btnDoneModal.addEventListener('click', () => this._closeMidiModal());
    this.el.midiModalBackdrop.addEventListener('click', () => this._closeMidiModal());

    document.querySelectorAll('[data-preset]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const preset = btn.getAttribute('data-preset');
        this.midi.applyPreset(preset);
        this.midi.stopLearn();
        this._renderMidiMappingModal();
        this._renderLegend();
        this.el.modalLearnStatus.textContent = `Préréglage « ${btn.textContent} » appliqué.`;
      });
    });

    // Support clavier pour tester sans batterie ou jouer au clavier
    window.addEventListener('keydown', (e) => {
      if (e.repeat) return;
      if (e.target && ['INPUT', 'SELECT', 'TEXTAREA'].includes(e.target.tagName)) return;

      const lane = DRUM_LANES.find((l) => l.keyCode === e.code);
      if (lane) {
        e.preventDefault();
        this.audio.ensureContext();
        this.handleDrumHit(lane.id, 0.95, performance.now());
      } else if (e.code === 'Enter') {
        e.preventDefault();
        this.audio.ensureContext();
        if (this.isPlaying) this.stopGame(false);
        else this.startGame();
      }
    });
  }

  _populatePatterns() {
    this.el.patternSelect.innerHTML = '';
    for (const pattern of BOOM_BAP_PATTERNS) {
      const opt = document.createElement('option');
      opt.value = pattern.id;
      opt.textContent = pattern.name;
      this.el.patternSelect.appendChild(opt);
    }
    this._updatePatternMeta();
  }

  _updatePatternMeta() {
    this.el.patternDifficulty.textContent = this.selectedPattern.difficulty;
    this.el.patternDescription.textContent = this.selectedPattern.description;
  }

  _renderLegend() {
    this.el.laneLegend.innerHTML = '';
    DRUM_LANES.forEach((lane, idx) => {
      const notes = this.midi.mapping[lane.id] || [];
      const item = document.createElement('div');
      item.className = 'legend-item';
      item.style.setProperty('--lane-color', lane.color);
      item.innerHTML = `
        <div class="legend-left">
          <span class="legend-name">${idx + 1}. ${lane.name}</span>
          <span class="legend-notes">MIDI : ${notes.length ? notes.join(', ') : 'Non assigné'}</span>
        </div>
        <span class="key-cap">${lane.keyLabel}</span>
      `;
      item.addEventListener('click', () => {
        this.audio.ensureContext();
        this.handleDrumHit(lane.id, 0.9, performance.now());
      });
      this.el.laneLegend.appendChild(item);
    });
  }

  _getBarDurationMs() {
    return (60000 / this.bpm) * 4;
  }

  _setBpm(newBpm) {
    const oldBarMs = this._getBarDurationMs();
    const nowMs = performance.now();

    if (this.isPlaying) {
      const barPos = (nowMs - this.zeroTimeMs) / oldBarMs;
      this.bpm = newBpm;
      const newBarMs = this._getBarDurationMs();
      this.zeroTimeMs = nowMs - barPos * newBarMs;

      // Recalculer les instants cibles des notes futures
      for (const inst of this.noteInstances.values()) {
        if (inst.status === 'pending') {
          inst.targetTimeMs = this.zeroTimeMs + (inst.barIndex + inst.phase) * newBarMs;
        }
      }
    } else {
      this.bpm = newBpm;
    }

    this.el.bpmSlider.value = String(newBpm);
    this.el.bpmValue.textContent = `${newBpm} BPM`;
  }

  _rebuildPattern() {
    this.patternEvents = buildPatternEvents(this.selectedPattern, this.swingPct);
    if (this.isPlaying) {
      const nowMs = performance.now();
      const barMs = this._getBarDurationMs();
      const currentBar = Math.max(0, Math.floor((nowMs - this.zeroTimeMs) / barMs));
      // Conserver les notes déjà jouées et régénérer à partir de la mesure suivante
      for (const [key, inst] of this.noteInstances.entries()) {
        if (inst.barIndex > currentBar && inst.status === 'pending') {
          this.noteInstances.delete(key);
        }
      }
      this.generatedMaxBar = currentBar;
      this._ensureNotesUntilBar(currentBar + 1);
    } else {
      this.noteInstances.clear();
      this.generatedMaxBar = -1;
    }
  }

  startGame() {
    this.audio.ensureContext();
    this.stats = this._createInitialStats();
    this._updateAllStatsUI();

    this.noteInstances.clear();
    this.generatedMaxBar = -1;
    this.lastBeatTriggered = null;

    const barMs = this._getBarDurationMs();
    const nowMs = performance.now();
    // Si décompte actif, Bar 0 démarre dans exactement 1 mesure (4 temps)
    this.zeroTimeMs = this.countInEnabled ? nowMs + barMs : nowMs;

    this._ensureNotesUntilBar(1);
    this.isPlaying = true;
    this.el.btnPlayPause.textContent = '❚❚ Pause / Arrêter';
  }

  stopGame(resetStats = true) {
    this.isPlaying = false;
    this.el.btnPlayPause.textContent = '▶ Démarrer';
    this.el.hudBar.textContent = '1';
    this.el.hudBeat.textContent = '1 / 4';

    if (resetStats) {
      this.stats = this._createInitialStats();
      this.noteInstances.clear();
      this.generatedMaxBar = -1;
      this._updateAllStatsUI();
    }
  }

  _ensureNotesUntilBar(targetMaxBar) {
    const barMs = this._getBarDurationMs();
    while (this.generatedMaxBar < targetMaxBar) {
      this.generatedMaxBar += 1;
      const barIdx = this.generatedMaxBar;
      for (const ev of this.patternEvents) {
        const key = `${barIdx}:${ev.laneId}:${ev.step}`;
        this.noteInstances.set(key, {
          key,
          barIndex: barIdx,
          laneId: ev.laneId,
          step: ev.step,
          phase: ev.phase,
          targetTimeMs: this.zeroTimeMs + (barIdx + ev.phase) * barMs,
          status: 'pending',
          guidePlayed: false
        });
      }
    }

    // Nettoyage des vieilles mesures (> 2 mesures passées)
    const minKeepBar = targetMaxBar - 3;
    for (const [key, inst] of this.noteInstances.entries()) {
      if (inst.barIndex < minKeepBar) {
        this.noteInstances.delete(key);
      }
    }
  }

  handleDrumHit(laneId, velocity, hitTimeMs) {
    const lane = DRUM_LANES.find((l) => l.id === laneId);
    if (!lane) return;

    this.audio.playDrum(laneId, velocity);

    // Si le jeu n'est pas lancé ou est pendant le décompte, retour visuel simple sans pénalité
    const effectiveHitMs = hitTimeMs + this.offsetMs;
    if (!this.isPlaying || effectiveHitMs < this.zeroTimeMs - TIMING_WINDOWS.OK) {
      this.renderer.triggerHitEffect(laneId, lane.color, '', lane.color, false);
      return;
    }

    // Rechercher la note 'pending' la plus proche dans la fenêtre de tolérance
    let bestNote = null;
    let bestAbsDelta = Infinity;
    let bestSignedDelta = 0;

    for (const inst of this.noteInstances.values()) {
      if (inst.laneId !== laneId || inst.status !== 'pending') continue;
      const signedDelta = effectiveHitMs - inst.targetTimeMs;
      const absDelta = Math.abs(signedDelta);
      if (absDelta <= TIMING_WINDOWS.OK && absDelta < bestAbsDelta) {
        bestAbsDelta = absDelta;
        bestSignedDelta = signedDelta;
        bestNote = inst;
      }
    }

    if (!bestNote) {
      // Frappe hors grille (stray hit) -> feedback visuel doux sans casser brutalement le groove si léger
      this.renderer.triggerHitEffect(laneId, lane.color, '', lane.color, false);
      return;
    }

    bestNote.status = 'hit';

    let label = 'OK';
    let color = '#2de2e6';
    let basePoints = 25;
    let isGreatOrBetter = false;

    if (bestAbsDelta <= TIMING_WINDOWS.PERFECT) {
      label = 'PERFECT!';
      color = '#ffd166';
      basePoints = 100;
      isGreatOrBetter = true;
      this.stats.perfect += 1;
    } else if (bestAbsDelta <= TIMING_WINDOWS.GREAT) {
      label = 'GREAT';
      color = '#38e58c';
      basePoints = 60;
      isGreatOrBetter = true;
      this.stats.great += 1;
    } else {
      const earlyLate = bestSignedDelta < 0 ? 'TÔT' : 'TARD';
      label = `OK · ${earlyLate}`;
      color = '#2de2e6';
      this.stats.ok += 1;
    }

    this.stats.combo += 1;
    if (this.stats.combo > this.stats.maxCombo) {
      this.stats.maxCombo = this.stats.combo;
    }

    const mult = this._getMultiplier();
    this.stats.score += basePoints * mult;

    this.stats.recentDeltas.push(bestSignedDelta);
    if (this.stats.recentDeltas.length > 16) {
      this.stats.recentDeltas.shift();
    }

    this.renderer.triggerHitEffect(laneId, lane.color, label, color, isGreatOrBetter);
    this._updateAllStatsUI();
  }

  _getMultiplier() {
    if (this.stats.combo >= 32) return 4;
    if (this.stats.combo >= 16) return 3;
    if (this.stats.combo >= 8) return 2;
    return 1;
  }

  _loop() {
    const nowMs = performance.now();
    const barMs = this._getBarDurationMs();

    let currentPhase = 0;
    let beatNumber = 1;
    let isCountIn = false;
    let countInValue = 4;

    if (this.isPlaying) {
      const elapsedMs = nowMs - this.zeroTimeMs;
      const barProgress = elapsedMs / barMs; // négatif pendant le décompte [-1, 0)
      const currentBar = Math.floor(barProgress);
      currentPhase = ((barProgress % 1) + 1) % 1;
      beatNumber = Math.floor(currentPhase * 4) + 1;

      if (barProgress < 0) {
        isCountIn = true;
        countInValue = beatNumber; // 1, 2, 3, 4
      }

      // Déclenchement métronome + nappe Lo-Fi à chaque changement de temps
      const beatKey = `${currentBar}:${beatNumber}`;
      if (beatKey !== this.lastBeatTriggered) {
        this.lastBeatTriggered = beatKey;
        const beatIndex = beatNumber - 1;
        this.audio.playMetronomeClick(beatIndex === 0);
        this.renderer.triggerBeatPulse(beatIndex === 0);

        if (!isCountIn) {
          this.audio.playBackingStep(currentBar, beatIndex, this.bpm);
        }

        this.el.hudBar.textContent = isCountIn ? 'PRÊT' : String(currentBar + 1);
        this.el.hudBeat.textContent = `${beatNumber} / 4`;
      }

      // Générer les notes à venir et détecter les notes ratées
      const activeBar = Math.max(0, currentBar);
      this._ensureNotesUntilBar(activeBar + 1);

      for (const inst of this.noteInstances.values()) {
        if (inst.barIndex >= 0 && !inst.guidePlayed) {
          const msUntilTarget = inst.targetTimeMs - nowMs;
          if (msUntilTarget < -20) {
            inst.guidePlayed = true;
          } else if (this.guideAudioEnabled && msUntilTarget <= 45) {
            inst.guidePlayed = true;
            if (inst.status !== 'hit') {
              this.audio.playDrum(inst.laneId, 0.58, true, msUntilTarget / 1000);
            }
          }
        }

        if (inst.status === 'pending' && nowMs - inst.targetTimeMs > TIMING_WINDOWS.OK) {
          inst.status = 'missed';
          this.stats.miss += 1;
          this.stats.combo = 0;
          this.renderer.triggerMissEffect(inst.laneId);
          this._updateAllStatsUI();
        }
      }

      const displayNotes = this._getCircleDisplayNotes(currentBar, currentPhase);
      this.renderer.render({
        currentPhase,
        bpm: this.bpm,
        beatNumber,
        combo: this.stats.combo,
        isPlaying: true,
        isCountIn,
        countInValue,
        clockwise: this.clockwise,
        notes: displayNotes
      });
    } else {
      // Aperçu statique du pattern sur les cercles imbriqués avant démarrage
      const previewNotes = this.patternEvents.map((ev) => ({
        laneId: ev.laneId,
        step: ev.step,
        phase: ev.phase,
        status: 'pending'
      }));
      this.renderer.render({
        currentPhase: 0,
        bpm: this.bpm,
        beatNumber: 1,
        combo: 0,
        isPlaying: false,
        isCountIn: false,
        countInValue: 4,
        clockwise: this.clockwise,
        notes: previewNotes
      });
    }

    requestAnimationFrame(() => this._loop());
  }

  /**
   * Associe à chaque logo sur le cercle le statut de l'occurrence pertinente
   * (celle qui approche de 12h ou vient juste de le dépasser).
   */
  _getCircleDisplayNotes(currentBar, currentPhase) {
    return this.patternEvents.map((ev) => {
      const diff = ev.phase - currentPhase;
      let targetBar = currentBar;
      if (diff < -0.5) targetBar = currentBar + 1;
      else if (diff >= 0.5) targetBar = currentBar - 1;

      let status = 'pending';
      if (targetBar >= 0) {
        const inst = this.noteInstances.get(`${targetBar}:${ev.laneId}:${ev.step}`);
        if (inst) status = inst.status;
      }

      return {
        laneId: ev.laneId,
        step: ev.step,
        phase: ev.phase,
        status
      };
    });
  }

  _updateAllStatsUI() {
    const s = this.stats;
    this.el.statScore.textContent = s.score.toLocaleString('fr-FR');
    this.el.statCombo.textContent = String(s.combo);
    this.el.statMaxCombo.textContent = String(s.maxCombo);
    this.el.statMultiplier.textContent = `x${this._getMultiplier()}`;

    this.el.countPerfect.textContent = String(s.perfect);
    this.el.countGreat.textContent = String(s.great);
    this.el.countOk.textContent = String(s.ok);
    this.el.countMiss.textContent = String(s.miss);

    const total = s.perfect + s.great + s.ok + s.miss;
    const weighted = s.perfect + s.great * 0.75 + s.ok * 0.45;
    const accuracy = total > 0 ? Math.round((weighted / total) * 100) : 100;
    this.el.statAccuracy.textContent = `${accuracy}%`;

    // Badge de groove
    if (total < 4) {
      this.el.rankBadge.textContent = 'POCKET';
    } else if (accuracy >= 94) {
      this.el.rankBadge.textContent = 'MPC MASTER';
    } else if (accuracy >= 82) {
      this.el.rankBadge.textContent = 'IN THE POCKET';
    } else if (accuracy >= 65) {
      this.el.rankBadge.textContent = 'GROOVY';
    } else {
      this.el.rankBadge.textContent = 'CALAGE...';
    }

    // Aiguille de décalage moyen tôt / tard
    if (s.recentDeltas.length > 0) {
      const avg = s.recentDeltas.reduce((acc, v) => acc + v, 0) / s.recentDeltas.length;
      const clamped = Math.max(-100, Math.min(100, avg));
      const pct = 50 + (clamped / 100) * 46;
      this.el.timingNeedle.style.left = `calc(${pct}% - 3px)`;
      const sign = avg > 0 ? '+' : '';
      this.el.timingAvgText.textContent = `Décalage moyen : ${sign}${Math.round(avg)} ms`;
    } else {
      this.el.timingNeedle.style.left = 'calc(50% - 3px)';
      this.el.timingAvgText.textContent = 'Décalage moyen : -- ms';
    }
  }

  _updateMidiStatusUI({ state, text, inputs }) {
    this.el.midiDot.className = `dot ${state}`;
    this.el.midiStatusText.textContent = text;

    const currentVal = this.el.midiInputSelect.value;
    this.el.midiInputSelect.innerHTML = '<option value="all">Toutes les entrées MIDI</option>';
    for (const inp of inputs) {
      const opt = document.createElement('option');
      opt.value = inp.id;
      opt.textContent = inp.name;
      this.el.midiInputSelect.appendChild(opt);
    }
    if (inputs.some((i) => i.id === currentVal)) {
      this.el.midiInputSelect.value = currentVal;
    }
  }

  _updateMidiMonitor({ note, velocity, deviceName, matchedLanes }) {
    const laneNames = matchedLanes
      .map((id) => DRUM_LANES.find((l) => l.id === id)?.shortName || id)
      .join(', ');
    const targetInfo = laneNames ? `→ ${laneNames}` : '→ Non assigné (ouvrir Config Pads MIDI)';
    this.el.lastMidiMonitor.textContent = `[${deviceName}] Note #${note} · Vélocité ${velocity} ${targetInfo}`;
  }

  _openMidiModal() {
    this.el.midiModal.classList.remove('hidden');
    this.el.modalLearnStatus.textContent = 'Prêt. Cliquez sur « Apprendre » puis frappez un pad.';
    this._renderMidiMappingModal();
  }

  _closeMidiModal() {
    this.midi.stopLearn();
    this.el.midiModal.classList.add('hidden');
  }

  _onMidiLearnCaptured(laneId, note) {
    const lane = DRUM_LANES.find((l) => l.id === laneId);
    this.el.modalLearnStatus.textContent = `Note MIDI #${note} assignée à « ${lane?.name || laneId} » !`;
    this._renderMidiMappingModal();
    this._renderLegend();
  }

  _renderMidiMappingModal() {
    this.el.midiMappingRows.innerHTML = '';
    for (const lane of DRUM_LANES) {
      const notes = this.midi.mapping[lane.id] || [];
      const isLearning = this.midi.learningLaneId === lane.id;

      const row = document.createElement('div');
      row.className = 'mapping-row';
      row.style.setProperty('--lane-color', lane.color);

      const info = document.createElement('div');
      info.className = 'mapping-info';

      const title = document.createElement('div');
      title.className = 'mapping-title';
      title.textContent = lane.name;

      const notesList = document.createElement('div');
      notesList.className = 'mapping-notes-list';
      if (notes.length === 0) {
        const empty = document.createElement('span');
        empty.className = 'muted-small';
        empty.textContent = 'Aucune note assignée';
        notesList.appendChild(empty);
      } else {
        for (const note of notes) {
          const chip = document.createElement('span');
          chip.className = 'note-chip';
          chip.innerHTML = `Note ${note} `;
          const removeBtn = document.createElement('button');
          removeBtn.textContent = '×';
          removeBtn.title = 'Retirer cette note';
          removeBtn.addEventListener('click', () => {
            this.midi.removeNoteFromLane(lane.id, note);
            this._renderMidiMappingModal();
            this._renderLegend();
          });
          chip.appendChild(removeBtn);
          notesList.appendChild(chip);
        }
      }

      info.appendChild(title);
      info.appendChild(notesList);

      const learnBtn = document.createElement('button');
      learnBtn.className = `btn btn-secondary btn-sm btn-learn ${isLearning ? 'listening' : ''}`;
      learnBtn.textContent = isLearning ? 'Frappez le pad...' : 'Apprendre (MIDI)';
      learnBtn.addEventListener('click', () => {
        if (this.midi.learningLaneId === lane.id) {
          this.midi.stopLearn();
          this.el.modalLearnStatus.textContent = 'Apprentissage annulé.';
        } else {
          this.midi.startLearn(lane.id);
          this.el.modalLearnStatus.textContent = `En écoute pour « ${lane.name} » : frappez votre pad MIDI...`;
        }
        this._renderMidiMappingModal();
      });

      row.appendChild(info);
      row.appendChild(learnBtn);
      this.el.midiMappingRows.appendChild(row);
    }
  }
}

window.addEventListener('DOMContentLoaded', () => {
  new BoomBapGame();
});
