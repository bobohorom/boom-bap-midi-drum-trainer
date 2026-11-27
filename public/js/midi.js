const STORAGE_KEY = 'boombap_midi_mapping_v1';

export const MIDI_PRESETS = {
  gm: {
    kick: [36, 35],
    snare: [38, 40, 37],
    hihat: [42, 44],
    openhh: [46, 49]
  },
  roland: {
    kick: [36],
    snare: [38, 40, 37],
    hihat: [42, 22, 44],
    openhh: [46, 26, 49, 55]
  },
  alesis: {
    kick: [36],
    snare: [38, 40],
    hihat: [42, 44, 21],
    openhh: [46, 23, 49]
  }
};

export class MidiManager {
  constructor({ onDrumHit, onStatusChange, onRawMidi, onLearnCaptured }) {
    this.onDrumHit = onDrumHit;
    this.onStatusChange = onStatusChange;
    this.onRawMidi = onRawMidi;
    this.onLearnCaptured = onLearnCaptured;

    this.midiAccess = null;
    this.selectedInputId = 'all';
    this.learningLaneId = null;
    this.lastLaneTriggerMs = new Map();
    this.debounceMs = 28; // Anti-rebond / crosstalk e-drum

    this.mapping = this._loadMapping();
  }

  _loadMapping() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed && Array.isArray(parsed.kick) && Array.isArray(parsed.snare)) {
          return parsed;
        }
      }
    } catch {
      // Ignorer erreurs localStorage
    }
    return structuredClone(MIDI_PRESETS.gm);
  }

  _saveMapping() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(this.mapping));
    } catch {
      // Ignorer erreurs quota
    }
  }

  applyPreset(presetKey) {
    const preset = MIDI_PRESETS[presetKey];
    if (!preset) return;
    this.mapping = structuredClone(preset);
    this._saveMapping();
  }

  addNoteToLane(laneId, note) {
    // Retirer la note des autres pistes pour éviter les doublons ambigus
    for (const id of Object.keys(this.mapping)) {
      this.mapping[id] = this.mapping[id].filter((n) => n !== note);
    }
    if (!this.mapping[laneId]) this.mapping[laneId] = [];
    this.mapping[laneId].push(note);
    this.mapping[laneId].sort((a, b) => a - b);
    this._saveMapping();
  }

  removeNoteFromLane(laneId, note) {
    if (!this.mapping[laneId]) return;
    this.mapping[laneId] = this.mapping[laneId].filter((n) => n !== note);
    this._saveMapping();
  }

  startLearn(laneId) {
    this.learningLaneId = laneId;
  }

  stopLearn() {
    this.learningLaneId = null;
  }

  setSelectedInput(inputId) {
    this.selectedInputId = inputId;
  }

  async init() {
    if (!navigator.requestMIDIAccess) {
      this.onStatusChange({
        state: 'error',
        text: 'Web MIDI non supporté (utilisez Chrome ou Edge, ou clavier Espace/F/J/K)',
        inputs: []
      });
      return;
    }

    try {
      this.midiAccess = await navigator.requestMIDIAccess({ sysex: false });
      this.midiAccess.onstatechange = () => this._refreshInputs();
      this._refreshInputs();
    } catch (err) {
      this.onStatusChange({
        state: 'error',
        text: `Accès MIDI refusé : ${err.message}`,
        inputs: []
      });
    }
  }

  _refreshInputs() {
    if (!this.midiAccess) return;
    const inputs = Array.from(this.midiAccess.inputs.values());

    for (const input of inputs) {
      input.onmidimessage = (event) => this._handleMidiMessage(event, input);
    }

    if (inputs.length === 0) {
      this.onStatusChange({
        state: 'warning',
        text: 'Aucune batterie MIDI détectée (Mode clavier actif : Espace / F / J / K)',
        inputs: []
      });
    } else {
      const names = inputs.map((i) => i.name || 'Périphérique MIDI').join(', ');
      this.onStatusChange({
        state: 'connected',
        text: `MIDI connecté : ${names}`,
        inputs: inputs.map((i) => ({ id: i.id, name: i.name || 'Entrée MIDI' }))
      });
    }
  }

  _handleMidiMessage(event, input) {
    if (this.selectedInputId !== 'all' && input.id !== this.selectedInputId) {
      return;
    }

    const data = event.data;
    if (!data || data.length < 2) return;

    const status = data[0] & 0xf0;
    const note = data[1];
    const velocity = data.length > 2 ? data[2] : 0;

    // Ignorer horloge MIDI, active sensing, et Note Off (0x80 ou Note On avec vel 0)
    if (status !== 0x90 || velocity === 0) return;

    const nowMs = performance.now();
    const matchedLanes = this._findLanesForNote(note);

    if (this.onRawMidi) {
      this.onRawMidi({
        note,
        velocity,
        deviceName: input.name || 'MIDI',
        matchedLanes
      });
    }

    // Mode apprentissage MIDI Learn
    if (this.learningLaneId) {
      const targetLane = this.learningLaneId;
      this.addNoteToLane(targetLane, note);
      this.learningLaneId = null;
      if (this.onLearnCaptured) {
        this.onLearnCaptured(targetLane, note);
      }
      return;
    }

    if (matchedLanes.length === 0) return;

    for (const laneId of matchedLanes) {
      const lastMs = this.lastLaneTriggerMs.get(laneId) || 0;
      if (nowMs - lastMs < this.debounceMs) {
        continue;
      }
      this.lastLaneTriggerMs.set(laneId, nowMs);
      this.onDrumHit(laneId, velocity / 127, nowMs, 'midi');
    }
  }

  _findLanesForNote(note) {
    const lanes = [];
    for (const [laneId, notes] of Object.entries(this.mapping)) {
      if (Array.isArray(notes) && notes.includes(note)) {
        lanes.push(laneId);
      }
    }
    return lanes;
  }
}
