/**
 * Synthétiseur Web Audio API orienté Boom Bap (MPC / SP-1200) + métronome + nappe Lo-Fi.
 */
export class BoomBapAudio {
  constructor() {
    this.ctx = null;
    this.masterGain = null;
    this.noiseBuffer = null;
    this.kitEnabled = true;
    this.metronomeEnabled = true;
    this.backingEnabled = true;
    this._distortionCurve = this._makeSoftClipCurve(24);
  }

  ensureContext() {
    if (!this.ctx) {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      this.ctx = new AudioCtx();
      this.masterGain = this.ctx.createGain();
      this.masterGain.gain.value = 0.85;

      // Léger compresseur de bus pour le punch Boom Bap
      const compressor = this.ctx.createDynamicsCompressor();
      compressor.threshold.value = -14;
      compressor.knee.value = 18;
      compressor.ratio.value = 4;
      compressor.attack.value = 0.004;
      compressor.release.value = 0.16;

      this.masterGain.connect(compressor);
      compressor.connect(this.ctx.destination);

      this.noiseBuffer = this._createNoiseBuffer(1.5);
    }

    if (this.ctx.state === 'suspended') {
      this.ctx.resume();
    }
    return this.ctx;
  }

  _createNoiseBuffer(durationSec) {
    const sampleRate = this.ctx.sampleRate;
    const length = Math.floor(sampleRate * durationSec);
    const buffer = this.ctx.createBuffer(1, length, sampleRate);
    const data = buffer.getChannelData(0);
    for (let i = 0; i < length; i++) {
      data[i] = Math.random() * 2 - 1;
    }
    return buffer;
  }

  _makeSoftClipCurve(amount) {
    const n = 1024;
    const curve = new Float32Array(n);
    const deg = Math.PI / 180;
    for (let i = 0; i < n; i++) {
      const x = (i * 2) / n - 1;
      curve[i] = ((3 + amount) * x * 20 * deg) / (Math.PI + amount * Math.abs(x));
    }
    return curve;
  }

  playDrum(laneId, velocity = 1.0, force = false, delaySec = 0) {
    if (!this.kitEnabled && !force) return;
    const ctx = this.ensureContext();
    const now = ctx.currentTime + Math.max(0, delaySec);
    const vel = Math.max(0.2, Math.min(1.15, velocity));

    switch (laneId) {
      case 'kick':
        this._triggerKick(now, vel);
        break;
      case 'snare':
        this._triggerSnare(now, vel);
        break;
      case 'hihat':
        this._triggerHiHat(now, vel, false);
        break;
      case 'openhh':
        this._triggerHiHat(now, vel, true);
        break;
    }
  }

  _triggerKick(now, vel) {
    const ctx = this.ctx;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    const shaper = ctx.createWaveShaper();
    shaper.curve = this._distortionCurve;

    osc.type = 'sine';
    osc.frequency.setValueAtTime(145, now);
    osc.frequency.exponentialRampToValueAtTime(52, now + 0.055);
    osc.frequency.exponentialRampToValueAtTime(38, now + 0.24);

    gain.gain.setValueAtTime(0.001, now);
    gain.gain.linearRampToValueAtTime(0.95 * vel, now + 0.005);
    gain.gain.exponentialRampToValueAtTime(0.001, now + 0.3);

    // Sub click d'attaque
    const clickOsc = ctx.createOscillator();
    const clickGain = ctx.createGain();
    clickOsc.type = 'triangle';
    clickOsc.frequency.setValueAtTime(900, now);
    clickOsc.frequency.exponentialRampToValueAtTime(120, now + 0.018);
    clickGain.gain.setValueAtTime(0.32 * vel, now);
    clickGain.gain.exponentialRampToValueAtTime(0.001, now + 0.02);

    osc.connect(shaper);
    shaper.connect(gain);
    gain.connect(this.masterGain);

    clickOsc.connect(clickGain);
    clickGain.connect(this.masterGain);

    osc.start(now);
    osc.stop(now + 0.32);
    clickOsc.start(now);
    clickOsc.stop(now + 0.025);
  }

  _triggerSnare(now, vel) {
    const ctx = this.ctx;

    // Corps tonal
    const osc = ctx.createOscillator();
    const oscGain = ctx.createGain();
    osc.type = 'triangle';
    osc.frequency.setValueAtTime(205, now);
    osc.frequency.exponentialRampToValueAtTime(118, now + 0.09);

    oscGain.gain.setValueAtTime(0.55 * vel, now);
    oscGain.gain.exponentialRampToValueAtTime(0.001, now + 0.14);

    osc.connect(oscGain);
    oscGain.connect(this.masterGain);
    osc.start(now);
    osc.stop(now + 0.15);

    // Timbre bruité sec (snappy boom bap)
    const noise = ctx.createBufferSource();
    noise.buffer = this.noiseBuffer;

    const filter = ctx.createBiquadFilter();
    filter.type = 'bandpass';
    filter.frequency.setValueAtTime(2200, now);
    filter.Q.value = 0.85;

    const highpass = ctx.createBiquadFilter();
    highpass.type = 'highpass';
    highpass.frequency.setValueAtTime(900, now);

    const noiseGain = ctx.createGain();
    noiseGain.gain.setValueAtTime(0.75 * vel, now);
    noiseGain.gain.exponentialRampToValueAtTime(0.001, now + 0.19);

    noise.connect(filter);
    filter.connect(highpass);
    highpass.connect(noiseGain);
    noiseGain.connect(this.masterGain);

    noise.start(now);
    noise.stop(now + 0.21);
  }

  _triggerHiHat(now, vel, isOpen) {
    const ctx = this.ctx;
    const duration = isOpen ? 0.32 : 0.065;

    const noise = ctx.createBufferSource();
    noise.buffer = this.noiseBuffer;

    const hp = ctx.createBiquadFilter();
    hp.type = 'highpass';
    hp.frequency.setValueAtTime(isOpen ? 5200 : 6800, now);

    const bp = ctx.createBiquadFilter();
    bp.type = 'bandpass';
    bp.frequency.setValueAtTime(isOpen ? 8600 : 10200, now);
    bp.Q.value = 1.1;

    const gain = ctx.createGain();
    gain.gain.setValueAtTime((isOpen ? 0.42 : 0.36) * vel, now);
    gain.gain.exponentialRampToValueAtTime(0.001, now + duration);

    noise.connect(hp);
    hp.connect(bp);
    bp.connect(gain);
    gain.connect(this.masterGain);

    noise.start(now);
    noise.stop(now + duration + 0.02);
  }

  playMetronomeClick(isDownbeat = false) {
    if (!this.metronomeEnabled) return;
    const ctx = this.ensureContext();
    const now = ctx.currentTime;

    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = 'sine';
    osc.frequency.setValueAtTime(isDownbeat ? 1320 : 880, now);
    osc.frequency.exponentialRampToValueAtTime(isDownbeat ? 820 : 560, now + 0.03);

    gain.gain.setValueAtTime(isDownbeat ? 0.28 : 0.17, now);
    gain.gain.exponentialRampToValueAtTime(0.001, now + 0.045);

    osc.connect(gain);
    gain.connect(this.masterGain);
    osc.start(now);
    osc.stop(now + 0.05);
  }

  /**
   * Joue un accord & basse Lo-Fi Boom Bap chaud pour accompagner le tempo.
   * @param {number} barIndex - Index de la mesure courante
   * @param {number} beatIndex - Temps 0..3
   * @param {number} bpm
   */
  playBackingStep(barIndex, beatIndex, bpm) {
    if (!this.backingEnabled) return;
    const ctx = this.ensureContext();
    const now = ctx.currentTime;
    const beatSec = 60 / bpm;

    // Progression 2 mesures jazzy Boom Bap : Cm9 -> Fm9
    const isSecondBar = barIndex % 2 === 1;
    const rootFreq = isSecondBar ? 87.31 : 65.41; // F2 / C2
    const chordFreqs = isSecondBar
      ? [261.63, 311.13, 392.0, 440.0] // Fm9 voicings
      : [233.08, 293.66, 349.23, 466.16]; // Cm9 voicings

    if (beatIndex === 0) {
      // Accord Rhodes filtré chaud sur le temps 1
      for (const f of chordFreqs) {
        const osc = ctx.createOscillator();
        const lp = ctx.createBiquadFilter();
        const gain = ctx.createGain();
        osc.type = 'triangle';
        osc.frequency.setValueAtTime(f, now);

        lp.type = 'lowpass';
        lp.frequency.setValueAtTime(1100, now);
        lp.frequency.exponentialRampToValueAtTime(420, now + beatSec * 1.8);

        gain.gain.setValueAtTime(0.001, now);
        gain.gain.linearRampToValueAtTime(0.045, now + 0.03);
        gain.gain.exponentialRampToValueAtTime(0.001, now + beatSec * 2.2);

        osc.connect(lp);
        lp.connect(gain);
        gain.connect(this.masterGain);
        osc.start(now);
        osc.stop(now + beatSec * 2.3);
      }

      // Basse sub sur le temps 1
      this._triggerBassNote(now, rootFreq, beatSec * 1.4);
    } else if (beatIndex === 2) {
      // Relance basse sur le temps 3
      this._triggerBassNote(now, rootFreq * (isSecondBar ? 0.89 : 1.189), beatSec * 0.9);
    }
  }

  _triggerBassNote(now, freq, duration) {
    const ctx = this.ctx;
    const osc = ctx.createOscillator();
    const lp = ctx.createBiquadFilter();
    const gain = ctx.createGain();

    osc.type = 'sawtooth';
    osc.frequency.setValueAtTime(freq, now);

    lp.type = 'lowpass';
    lp.frequency.setValueAtTime(340, now);
    lp.frequency.exponentialRampToValueAtTime(130, now + duration);

    gain.gain.setValueAtTime(0.001, now);
    gain.gain.linearRampToValueAtTime(0.18, now + 0.02);
    gain.gain.exponentialRampToValueAtTime(0.001, now + duration);

    osc.connect(lp);
    lp.connect(gain);
    gain.connect(this.masterGain);
    osc.start(now);
    osc.stop(now + duration + 0.03);
  }
}
