# BOOM BAP ORBIT — Jeu de Batterie MIDI 90 BPM

<img width="1907" height="1130" alt="Screenshot 2026-11-27 125535" src="https://github.com/user-attachments/assets/da9bfd18-f11f-48f0-9a66-6b02f16cef1c" />

Jeu de rythme circulaire temps réel pour batterie électronique connectée en **USB-MIDI**, conçu autour de grooves **Boom Bap à 90 BPM**.  
Chaque élément de batterie dispose de son propre cercle concentrique dans lequel les logos correspondants tournent au tempo et doivent être frappés lorsqu'ils traversent le faisceau lumineux en haut (**12h**).

**[🎮 Ouvrir la démo en ligne](https://bobohorom.github.io/boom-bap-midi-drum-trainer/)** (après activation de GitHub Pages)

Pour la première publication, activez GitHub Pages dans **Settings > Pages > Build and deployment > Source : GitHub Actions**. Le workflow `.github/workflows/deploy-pages.yml` publie alors le contenu de `public/` et redéploie automatiquement les changements de la version web. Ouvrez la démo dans Chrome ou Edge pour utiliser le Web MIDI.

---

## Démarrage rapide

### Prérequis
- **Node.js** (testé avec v20.15.0, aucune dépendance npm externe requise)
- Un navigateur compatible **Web MIDI API** : **Google Chrome** ou **Microsoft Edge** (recommandé)
- Optionnel : batterie électronique branchée en USB-MIDI (un mode clavier/clic est intégré pour tester sans batterie)

### Lancer l'application

```powershell
cd chemin\vers\boom-bap-midi-drum-trainer
npm start
```

Puis ouvrez **http://localhost:3000** dans Chrome ou Edge.  
*(Web MIDI nécessite un contexte sécurisé `http://localhost` ou `https://` et ne fonctionne pas en ouvrant directement `index.html` via `file://`.)*

### Raccourcis clavier (mode test / sans batterie)
- `Espace` : **Grosse Caisse (Kick)**
- `F` : **Caisse Claire (Snare)**
- `J` : **Charleston Fermé (Hi-Hat)**
- `K` : **Charleston Ouvert (Open HH)**
- `Entrée` : **Démarrer / Arrêter**
- Un clic sur une ligne de la légende de gauche déclenche également la frappe correspondante.

---

## Fonctionnalités principales

- **Cercles imbriqués rotatifs** (de l'intérieur vers l'extérieur) :
  1. **Grosse Caisse** (`#ff8c38`)
  2. **Caisse Claire** (`#2de2e6`)
  3. **Charleston Fermé** (`#38e58c`)
  4. **Charleston Ouvert** (`#b967ff`)
- **Disposition fidèle au pattern et au swing MPC** : les logos vectoriels de chaque élément sont placés autour de leur cercle selon le pas (16 doubles croches par mesure) et décalés dynamiquement selon le pourcentage de **Swing MPC** (50 % à 64 %).
- **5 patterns Boom Bap intégrés** (90 BPM par défaut, tempo réglable de 60 à 130 BPM) :
  - *Boom Bap Classique (90s)*
  - *Échauffement Boom Bap*
  - *Queensbridge Bounce*
  - *Detroit Swing & Turnaround*
  - *NY State 16th Hats*
- **Web MIDI & Apprentissage des pads (`Config Pads MIDI`)** :
  - Préréglages **General MIDI**, **Roland V-Drums** et **Alesis Nitro / Surge**.
  - Mode **Apprendre (MIDI)** pour mapper n'importe quel pad/cymbale (sauvegardé dans `localStorage` sous `boombap_midi_mapping_v1`).
  - Filtre anti-rebond / crosstalk (`28 ms` par piste) et calibration de latence MIDI (`-60 ms` à `+60 ms`).
  - Moniteur MIDI temps réel affichant la dernière note et vélocité reçues.
- **Moteur Audio Web Audio API (sans samples externes)** :
  - Synthèse dédiée Boom Bap (Kick saturé, Snare claquante, Hi-Hats filtrés).
  - **Son guide du pattern (auto)** : joue automatiquement le son attendu des pads au passage à 12h (utile pour apprendre un groove ou quand le son batterie navigateur est coupé pour écouter son module externe).
  - Métronome, décompte 4 temps (*Count-in*) et nappe Lo-Fi / basse Boom Bap sur 2 mesures (`Cm9` → `Fm9`).
- **Scoring & Précision** :
  - Fenêtres de jugement : `PERFECT` (±35 ms), `GREAT` (±75 ms), `OK` (±115 ms, avec indication `TÔT` / `TARD`).
  - Combo, multiplicateur (`x1` à `x4`), précision pondérée et aiguille temps réel de décalage moyen.

---

## Architecture du projet

```text
boom-bap-midi-drum-trainer
├── README.md                 # Documentation utilisateur & développeur
├── package.json              # Script `npm start`
├── server.js                 # Serveur HTTP statique Node.js (port 3000, 127.0.0.1)
├── public/
    ├── index.html            # Structure UI (panneaux gauche/droit, canvas central, modal MIDI)
    ├── style.css             # Thème sombre studio MPC, responsive
    └── js/
        ├── patterns.js       # Définition des 4 pistes, 5 patterns Boom Bap et calcul du swing
        ├── audio.js          # Synthétiseur Web Audio Boom Bap, métronome et nappe Lo-Fi
        ├── midi.js           # Connexion Web MIDI, préréglages, MIDI Learn et anti-rebond
        ├── renderer.js       # Rendu Canvas HiDPI des cercles imbriqués, logos et effets
        └── game.js           # Boucle principale, horloge de mesure, matching des frappes et HUD
└── python_version/           # Version de bureau native PySide6
```

### Points techniques importants pour les futures évolutions

1. **Synchronisation et bouclage sans coupure (`public/js/game.js`)** :
   - Les notes concrètes sont générées dans `noteInstances` sur une fenêtre glissante de mesures (`[currentBar - 1, currentBar + 1]`) avec un `targetTimeMs` absolu. Cela évite tout bug de correspondance au passage de la fin d'une mesure (`phase ~ 0.98`) au début de la suivante (`phase ~ 0.02`).
   - `_getCircleDisplayNotes` sélectionne pour chaque logo du cercle l'occurrence la plus proche du sommet (`currentBar - 1`, `currentBar` ou `currentBar + 1`) afin de garder un état visuel cohérent avant et après 12h.
2. **Planification audio du guide (`public/js/audio.js` & `game.js`)** :
   - `playDrum(laneId, velocity, force, delaySec)` accepte un délai en secondes ajouté à `ctx.currentTime`, ce qui permet à la boucle `requestAnimationFrame` de planifier les sons guides avec un lookahead de `45 ms` sans gigue liée au framerate.
3. **Modules ES natifs sans bundler** :
   - Le front utilise directement `<script type="module" src="js/game.js">` sans étape de build (`vite`/`webpack`). Toute modification dans `public/` est immédiatement visible en rechargeant la page (le serveur envoie `Cache-Control: no-cache`).

---

## Vérifications après modification

Le projet n'ayant pas de suite de tests npm dédiée, vérifiez la validité syntaxique et logique après vos changements avec :

```powershell
node --check server.js
node --experimental-vm-modules --input-type=module -e "import fs from 'fs'; import vm from 'vm'; for (const f of ['public/js/patterns.js','public/js/audio.js','public/js/midi.js','public/js/renderer.js','public/js/game.js']) { new vm.SourceTextModule(fs.readFileSync(f, 'utf8')); console.log('VALID ESM:', f); }"
```

## Version native Python

Une version de bureau native basée sur PySide6 est disponible dans [`python_version/`](./python_version/). Consultez son [README](./python_version/README.md) pour l'installation et le lancement.

---

## Idées d'évolutions naturelles

- Éditeur de grille interactif (cliquer directement sur les cercles ou sur un séquenceur 16 pas pour créer ses propres patterns et les sauvegarder en `localStorage`).
- Support de patterns sur **2 ou 4 mesures** avec variations / fills de fin de boucle.
- Détection de vélocité dynamique (ghost notes sur la caisse claire vs accents).
- Mode **Enregistrement / Replay** ou export des statistiques de session (précision par élément de batterie).
