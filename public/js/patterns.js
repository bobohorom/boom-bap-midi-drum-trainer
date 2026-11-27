export const DRUM_LANES = [
  {
    id: 'kick',
    name: 'Grosse Caisse',
    shortName: 'KICK',
    color: '#ff8c38',
    glowColor: 'rgba(255, 140, 56, 0.45)',
    keyCode: 'Space',
    keyLabel: 'Espace'
  },
  {
    id: 'snare',
    name: 'Caisse Claire',
    shortName: 'SNARE',
    color: '#2de2e6',
    glowColor: 'rgba(45, 226, 230, 0.45)',
    keyCode: 'KeyF',
    keyLabel: 'F'
  },
  {
    id: 'hihat',
    name: 'Charleston Fermé',
    shortName: 'HI-HAT',
    color: '#38e58c',
    glowColor: 'rgba(56, 229, 140, 0.45)',
    keyCode: 'KeyJ',
    keyLabel: 'J'
  },
  {
    id: 'openhh',
    name: 'Charleston Ouvert',
    shortName: 'OPEN HH',
    color: '#b967ff',
    glowColor: 'rgba(185, 103, 255, 0.45)',
    keyCode: 'KeyK',
    keyLabel: 'K'
  }
];

export const BOOM_BAP_PATTERNS = [
  {
    id: 'classic-90s',
    name: 'Boom Bap Classique (90s)',
    difficulty: 'Intermédiaire',
    defaultBpm: 90,
    defaultSwing: 56,
    description:
      'Le groove signature des années 90 : kick syncopé avant le 3e temps, caisse claire sèche sur 2 et 4, charleston en croches avec ouverture sur le 4&.',
    steps: {
      kick: [0, 3, 7, 8, 10],
      snare: [4, 12],
      hihat: [0, 2, 4, 6, 8, 10, 12],
      openhh: [14]
    }
  },
  {
    id: 'warmup-pocket',
    name: 'Échauffement Boom Bap',
    difficulty: 'Débutant',
    defaultBpm: 90,
    defaultSwing: 54,
    description:
      'Idéal pour se caler dans le pocket à 90 BPM : kick solide, backbeat sur 2 et 4 et charleston régulier à la croche.',
    steps: {
      kick: [0, 8, 10],
      snare: [4, 12],
      hihat: [0, 2, 4, 6, 8, 10, 12, 14],
      openhh: []
    }
  },
  {
    id: 'premier-bounce',
    name: 'Queensbridge Bounce',
    difficulty: 'Intermédiaire',
    defaultBpm: 90,
    defaultSwing: 57,
    description:
      'Inspiré DJ Premier : double croche de kick en rebond, caisse claire lourde et tension rythmique en fin de mesure.',
    steps: {
      kick: [0, 3, 8, 11, 14],
      snare: [4, 12],
      hihat: [0, 2, 4, 6, 8, 10, 12, 14],
      openhh: [6]
    }
  },
  {
    id: 'dilla-swing',
    name: 'Detroit Swing & Turnaround',
    difficulty: 'Avancé',
    defaultBpm: 90,
    defaultSwing: 60,
    description:
      'Groove très swingué façon MPC3000 avec kick décalé, note fantôme de caisse claire en fin de mesure et charleston ouvert.',
    steps: {
      kick: [0, 6, 9, 14],
      snare: [4, 12, 15],
      hihat: [0, 2, 4, 6, 8, 10, 12],
      openhh: [14]
    }
  },
  {
    id: 'ny-double-hat',
    name: 'NY State 16th Hats',
    difficulty: 'Avancé',
    defaultBpm: 90,
    defaultSwing: 55,
    description:
      'Charlestons en doubles croches roulées façon SP-1200 et placements de grosse caisse incisifs.',
    steps: {
      kick: [0, 2, 7, 10, 13],
      snare: [4, 12],
      hihat: [0, 1, 2, 4, 6, 8, 9, 10, 12, 14],
      openhh: [15]
    }
  }
];

/**
 * Retourne la phase normalisée [0, 1) d'un pas (0..15) dans la mesure en tenant compte du swing MPC.
 * @param {number} stepIndex - Pas de 0 à 15 (doubles croches).
 * @param {number} swingPct - Pourcentage de swing (50 = binaire droit, 56-62 = Boom Bap).
 * @returns {number} Phase dans [0, 1).
 */
export function getSwungStepPhase(stepIndex, swingPct = 56) {
  const clampedSwing = Math.max(50, Math.min(66, swingPct));
  const pairIndex = Math.floor(stepIndex / 2);
  const isOddSixteenth = stepIndex % 2 === 1;
  const pairStartPhase = pairIndex / 8;

  if (!isOddSixteenth) {
    return pairStartPhase;
  }
  const eighthSpan = 1 / 8;
  return pairStartPhase + eighthSpan * (clampedSwing / 100);
}

/**
 * Construit la liste triée des événements d'une mesure pour un pattern donné.
 * @param {object} pattern
 * @param {number} swingPct
 */
export function buildPatternEvents(pattern, swingPct) {
  const events = [];
  for (const lane of DRUM_LANES) {
    const laneSteps = pattern.steps[lane.id] || [];
    for (const step of laneSteps) {
      events.push({
        laneId: lane.id,
        step,
        phase: getSwungStepPhase(step, swingPct)
      });
    }
  }
  events.sort((a, b) => a.phase - b.phase);
  return events;
}
