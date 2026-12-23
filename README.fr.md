<div align="center">

![CPC-MIDI : un soleil en forme de prise MIDI se lève sur un clavier de piano](docs/assets/img/cpc-midi.png)

```
Ready
RUN"MIDITEST
█
```

**Joue sur ton Amstrad CPC 6128 avec un clavier MIDI.**
Un module MIDI 6N138, un Arduino Pro Micro et quelques fils sur la prise imprimante. Le Pro Micro reçoit les notes, jette l'horloge et les donne au CPC une par une, au rythme où il peut les jouer. Le programme MIDITEST les joue sur l'AY-3-8912, avec 24 sons chiptune et la molette de hauteur.

![Plateforme](https://img.shields.io/badge/Amstrad-CPC%206128-000080?style=flat-square&labelColor=FFFF00)
![MIDI](https://img.shields.io/badge/MIDI%20IN-31%20250%20bauds-000080?style=flat-square&labelColor=00FFFF)
![Firmware](https://img.shields.io/badge/firmware-Pro%20Micro%205%20V-000080?style=flat-square&labelColor=FF8000)
![Langage](https://img.shields.io/badge/Z80-assembleur%20rasm-000080?style=flat-square&labelColor=00FF00)
[![Release](https://img.shields.io/badge/release-v1.2-000080?style=flat-square&labelColor=FF00FF)](https://github.com/ChristopheCruz/CPC-MIDI/releases/latest)

🇫🇷 Français · [🇬🇧 English](README.md) · [🇪🇸 Español](README.es.md)

</div>

> **Essayé sur un vrai CPC 6128** le 22 décembre 2026 : 7 294 messages reçus du clavier, aucun perdu par le Pro Micro.

## 🔌 Le montage

![Schéma de câblage : clavier MIDI, module 6N138, Pro Micro, prise imprimante du CPC 6128](docs/assets/img/cablage.png)

| De | Vers | |
|---|---|---|
| Pro Micro **VCC** | module **VCC** | 5 V |
| Pro Micro **GND** | module **GND** | masse |
| module **RX** | Pro Micro **RXI** (broche 0) | notes reçues, sans croiser |
| Pro Micro **GND** | CPC, une broche de **19 à 26** | masse, indispensable |
| Pro Micro **TXO** (broche 1) | CPC **11** (BUSY), par 470 Ω | notes triées |
| CPC **1** (STROBE), par 470 Ω | Pro Micro **2** | facultatif, pour le futur synthé |

- Le Pro Micro doit être la version **5 V / 16 MHz** : l'autre ne supporte pas les 5 V du CPC.
- La broche 11 ne doit recevoir que le Pro Micro : retire un éventuel fil direct depuis le module.

## 💾 Démarrer

1. **Firmware.** Dans l'IDE Arduino, ouvre `promicro/promicro.ino`, choisis la carte « Arduino Leonardo » et téléverse. Le fichier `.hex` prêt à l'emploi est dans la [release](https://github.com/ChristopheCruz/CPC-MIDI/releases/latest).
2. **Câblage.** Tout éteint, suis le schéma ci-dessus.
3. **Disquette.** Mets [`miditest.dsk`](https://github.com/ChristopheCruz/CPC-MIDI/releases/latest/download/miditest.dsk) sur ton Gotek ou sur une vraie disquette.
4. **Sans clavier.** Alimente d'abord le Pro Micro, puis lance `RUN"MIDITEST` et le test 4. Tu dois entendre **do mi sol** toutes les 4 secondes.
5. **Avec le clavier.** Branche-le sur le module : do mi sol s'arrête, et le CPC joue tes notes.

📖 **Le tutoriel complet**, avec les étapes, les vérifications et les pannes, est dans [`docs/index.html`](docs/index.html) : ouvre-le dans un navigateur après avoir téléchargé le dépôt, ou prends `cpc-midi-tutoriel.zip` dans la release.

## 🎹 MIDITEST

| ![Le menu de MIDITEST : l'image du projet, puis les quatre tests](docs/assets/img/menu.png) | ![Le test JOUER : 24 sons, la dernière note, la molette et un clavier de piano](docs/assets/img/jouer.png) |
|---|---|

| Test | À quoi il sert |
|---|---|
| **1 SONDE** | Le signal arrive-t-il ? Compte les fronts sur l'entrée cassette et sur BUSY. |
| **2 CAPTURE** | Est-il propre ? Enregistre 205 ms, décode les octets et donne un verdict. |
| **3 RECEPTION** | Que dit le clavier ? Affiche chaque message MIDI en clair. |
| **4 JOUER** | Une note à la fois, 24 sons : ondes simples, accords, arpèges, échos, cloches, percussions. Flèches, ou programmes 1 à 24. La molette de hauteur plie la note de ±2 demi-tons. |

**Les 24 sons :** 1 carré · 2 octave · 3 chorus · 4 buzzer · 5 triangle · 6 sync · 7 pincé · 8 bruit · 9 vibrato · 10 écho · 11 basse · 12 orgue · 13 cordes · 14 cloche · 15 quinte · 16 accord majeur · 17 accord mineur · 18 arpège majeur · 19 arpège mineur · 20 arpège d'octave · 21 laser · 22 pièce · 23 sirène · 24 batterie (une percussion par touche)

`ESPACE` revient au menu. `RETURN` affiche tout de suite les compteurs, mais pas en plein jeu : une note pourrait manquer. Le compteur **Sautes** peut monter : ce sont les octets de réveil du Pro Micro, pas des notes perdues.

## 🧠 Comment ça marche

Le CPC n'a pas de liaison série : MIDITEST lit le signal bit par bit, un toutes les 32 µs. Pendant qu'il joue une note, il n'écoute plus, et ce qui arrive à ce moment-là est perdu. Le Pro Micro écoute toujours. Il garde les notes en mémoire, laisse 2 ms au CPC après chacune, et le réveille d'un octet sans effet après un silence.

- **0 message perdu sur 36 472** en simulation : jeu très rapide, molette, changements de son, reprise pendant l'affichage. Relié directement au module, le CPC en perd 5 à 17 %.
- **3 ms de retard** par note, 9 ms sur la première après une seconde de silence.

## 🧪 Les expériences

Six essais ont mené à ce montage. Chacun a son tag, avec le code et la disquette de l'époque :

| | Essai | Sur le vrai CPC |
|---|---|---|
| 1 | Le module directement sur le CPC, par la cassette ou BUSY | 🔴 rate souvent des notes |
| 2 | Décoder d'abord, afficher ensuite | 🟠 presque parfait |
| 3 | Huit sons chiptune | 🔴 beaucoup d'erreurs |
| 4 | Lire les octets même pendant le traitement | 🔴 ne marche pas |
| 5 | MIDITEST v1.1, retour à ce qui marchait | 🟠 limité en jeu rapide (simulation) |
| 6 | Un Pro Micro entre le module et le CPC | 🟢 **ça marche** |

➡️ [Le carnet des expériences](docs/experiences.md)

## 🛠️ Fabriquer et tester

```bash
RASM=/chemin/rasm ./build.sh       # la disquette (build.bat sous Windows)
pip install z80
python tools/test_miditest.py      # MIDITEST sur un CPC simulé (51 tests)
python tools/test_loader.py        # l'écran de chargement (6 tests)
python tools/test_promicro.py      # le firmware et toute la chaîne (21 tests, demande g++)
```

## 📁 Organisation

| Dossier | Contenu |
|---|---|
| `promicro/` | le firmware du Pro Micro (Arduino) |
| `src/` | MIDITEST et son chargeur (assembleur Z80, rasm) |
| `build/` | la disquette prête à l'emploi |
| `docs/` | le tutoriel, le carnet des expériences, les images |
| `tools/` | le CPC simulé, les tests, l'écran de chargement, les captures |

## 🗺️ La suite

Un **synthé chiptune** pour le CPC, joué depuis le clavier MIDI. Avec le fil STROBE, le CPC viendra chercher les notes quand il sera prêt.

Voir aussi [SEQ-16](https://github.com/ChristopheCruz/CPC-SEQ-16), le séquenceur chiptune, et [CPC DISK](https://github.com/ChristopheCruz/CPC-DISK), l'éditeur de disquettes.

## 📜 Licence

[MIT](LICENSE). Les polices du tutoriel (Press Start 2P, VT323) sont sous licence [OFL](docs/assets/fonts), comme celle de MIDITEST, tirée de Press Start 2P. Amstrad, Schneider, CPC et Arduino sont des marques de leurs propriétaires respectifs.
