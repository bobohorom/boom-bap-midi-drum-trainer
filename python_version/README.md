# BOOM BAP ORBIT — Version Native Python (PySide6)

Portage natif Windows/Desktop de **BOOM BAP ORBIT** : jeu de rythme circulaire à 90 BPM sur des grooves Boom Bap avec batterie électronique MIDI, rendu vectoriel HiDPI et synthèse audio temps réel.

## Stack technique
- **Interface & Rendu 60 FPS** : `PySide6` (`QPainter` antialiasé)
- **Synthèse audio Boom Bap** : `numpy` + `sounddevice` (sans fichiers audio externes)
- **MIDI matériel** : `mido` + `python-rtmidi` (détection automatique des ports, presets GM / Roland / Alesis, mode MIDI Learn et persistance dans `~/.boombap_orbit_midi.json`)

## Installation & Lancement

Avec `pip` :

```powershell
cd python_version
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

## Contrôles clavier (mode test sans batterie)
- `Espace` : Grosse Caisse (`KICK`)
- `F` : Caisse Claire (`SNARE`)
- `J` : Charleston Fermé (`HI-HAT`)
- `K` : Charleston Ouvert (`OPEN HH`)
- `Entrée` : Démarrer / Pause
