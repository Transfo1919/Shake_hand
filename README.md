# 🤝 shake_hand.py — Premiers pas : contrôle des mains Inspire RH56E2

Premier programme écrit pour contrôler les mains du Unitree G1 — une poignée de main réactive pilotée uniquement par le **capteur tactile de paume**, sans SDK ni driver C++, en Modbus TCP direct.

## 🎯 Objectif

Détecter quand une personne pose la main dans la paume du robot, fermer les doigts progressivement pour "serrer" en retour, puis détecter le relâchement et rouvrir automatiquement — le tout piloté par les capteurs, sans minuterie arbitraire.

## 🧰 Matériel

| Élément | Détail |
|---|---|
| Robot | Unitree G1 |
| Mains | Inspire **RH56E2** (= RH56DFTP) — 6 actionneurs, capteur tactile paume 8×14 |
| Main utilisée pour ce script | Gauche — IP `192.168.123.211` |
| Connexion | Modbus TCP direct (pas de SDK C++ nécessaire) |

## 📦 Installation

### Dépendances

```bash
pip3.8 install pymodbus==3.6.9
```

> ⚠️ Version épinglée volontairement — l'API `pymodbus` a changé entre les versions majeures (le nom des méthodes de lecture/écriture de registres diffère selon la version).

### Configuration réseau

Aucune configuration réseau supplémentaire n'est nécessaire si tu es déjà connecté au robot en RJ45 (`192.168.123.164`) : les mains sont sur le même sous-réseau.

| Main | IP | Port | Device ID |
|---|---|---|---|
| Droite | `192.168.123.210` | `6000` | `1` |
| Gauche | `192.168.123.211` | `6000` | `1` |

## 🚀 Utilisation

```bash
python3.8 shake_hand.py
```

Le script se connecte automatiquement à la main configurée, ouvre la main au démarrage, puis attend un contact.

### Machine à états

```
EN ATTENTE   → surveille la paume (registre 4900)
     ↓ contact détecté
FERMETURE    → ferme les doigts progressivement (pas à pas, pas d'un coup)
     ↓ grip cible atteint
SERRAGE      → maintient la position, surveille la force (sécurité max)
     ↓ paume relâchée
RELÂCHEMENT  → rouvre la main complètement
     ↓
EN ATTENTE   (boucle)
```

### Paramètres réglables (en haut du fichier)

| Paramètre | Valeur par défaut | Rôle |
|---|---|---|
| `TARGET_GRIP` | `400` | Force/position cible de serrage (0-1000) |
| `MAX_GRIP` | `2000` | Sécurité — au-delà, la main réduit le grip |
| `SPEED` | `250` | Vitesse de fermeture (0-1000) |
| `GRIP_STEP` | `30` | Incrément de fermeture par cycle (progressivité) |
| `PALM_CONTACT_POINTS` | `3` | Nb de points tactiles actifs pour valider un contact |
| `PALM_RELEASE_POINTS` | `1` | Nb de points en dessous duquel la paume est jugée libre |

## 📡 Registres Modbus utilisés

| Registre | Rôle | Sens |
|---|---|---|
| `1474` | Position setpoint (0=ouvert → 1000=fermé), × 6 doigts | Écriture |
| `1498` | Force setpoint (0-3000) | Écriture |
| `1522` | Vitesse setpoint (0-1000) | Écriture |
| `1534` | Position actuelle | Lecture |
| `1582` | Force actuelle (grammes) | Lecture |
| `4900` | Paume tactile — 112 points (grille 8×14, valeurs 0-4095) | Lecture |

**Ordre des 6 doigts** (index dans les tableaux de registres) :
```
[0] auriculaire     [1] annulaire   [2] majeur          [3] index   
[4] pouce-flexion   [5] pouce-rotation
```

## Premier test (cliquez sur l'image)

[![Démo shake_hand.py](https://thumb.photo-ac.com/85/855da821a295d451eb51469beb00d394_t.jpeg)](https://youtube.com/shorts/c3hc7t0n-mU?feature=share)

### Approche par force (`FORCE_ACT`) abandonnée
- **Problème** : une première version tentait de détecter le contact via la force lue (registre `1582`), avec une "baseline" calibrée au démarrage pour soustraire le bruit de fond.
- **Cause** : la baseline s'est révélée **très instable** sur la main gauche (mesurée à 167, puis 464, puis 1391 selon les essais) — le bruit de fond du capteur de force n'est pas constant.
- **Solution** : abandon de l'approche "force + baseline" au profit d'une détection **directe sur le capteur tactile de paume** (registre `4900`), beaucoup plus fiable pour détecter un contact franc.
- **Statut** : résolu — c'est la version documentée ici.

### Fermeture brutale au premier contact
- **Problème** : dans une itération intermédiaire (variante "compliance"), la main démarrait quasiment fermée dès le contact détecté.
- **Cause** : le delta de force était déjà élevé au moment du contact, faute de calibration temps réel correcte.
- **Solution** : fermeture **progressive** via `GRIP_STEP` (incrément à chaque cycle) plutôt qu'un saut direct vers la position cible — c'est cette logique progressive qui est retenue dans `shake_hand.py`.
- **Statut** : résolu.

### Relâchement trop sensible
- **Problème** : un seul point tactile actif suffisait à déclencher un relâchement, provoquant des oscillations fermeture/ouverture.
- **Solution** : distinction entre le seuil de **détection de contact** (`PALM_CONTACT_POINTS`) et le seuil de **relâchement** (`PALM_RELEASE_POINTS`), avec une marge entre les deux.
- **Statut** : résolu.

## 🛑 Sécurité

- Force max mesurée de la main : **~150N** (≈30N par doigt) — `MAX_GRIP` sert de garde-fou logiciel, à ne jamais désactiver.
- **Ouverture d'urgence** (à garder sous la main pendant les tests) :
  ```bash
  python3.8 -c "
  from pymodbus.client import ModbusTcpClient
  c = ModbusTcpClient('192.168.123.211', port=6000)
  c.connect()
  c.write_registers(1474, [0,0,0,0,0,0], 1)
  print('Main ouverte')
  c.close()
  "
  ```

## ➡️ Suite logique

Ce script (`shake_hand.py` / `shake_hand.py`) a ensuite évolué vers une version intégrant le SDK Unitree pour lever/baisser le bras (`ExecuteAction` 27/99) en plus du contrôle des doigts — le capteur de paume pilotant tout le timing, sans minuterie artificielle.
