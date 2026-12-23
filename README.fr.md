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

🌐 **[Le site](https://cpc-midi.slr-ai.com/fr/)** · 🎧 [Écouter les 24 sons](https://cpc-midi.slr-ai.com/fr/#sounds) · 📖 [Le tutoriel](https://cpc-midi.slr-ai.com/fr/tutoriel.html)

</div>

> **Essayé sur un vrai CPC 6128** le 22 décembre 2026, avec MIDITEST v1.1 : 7 294 messages reçus du clavier, aucun perdu par le Pro Micro.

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
- Il existe un autre montage, par la prise cassette, mais [il ne marche pas](#cassette).

## 💾 Démarrer

1. **Firmware.** Dans l'IDE Arduino, ouvre `promicro/promicro.ino`, choisis la carte « Arduino Leonardo » et téléverse. Le fichier `.hex` prêt à l'emploi est dans la [release](https://github.com/ChristopheCruz/CPC-MIDI/releases/latest).
2. **Câblage.** Tout éteint, suis le schéma ci-dessus.
3. **Disquette.** Mets [`miditest-fr.dsk`](https://github.com/ChristopheCruz/CPC-MIDI/releases/latest/download/miditest-fr.dsk) sur ton Gotek ou sur une vraie disquette. Elle existe aussi en [anglais](https://github.com/ChristopheCruz/CPC-MIDI/releases/latest/download/miditest-en.dsk) et en [espagnol](https://github.com/ChristopheCruz/CPC-MIDI/releases/latest/download/miditest-es.dsk).
4. **Sans clavier.** Alimente d'abord le Pro Micro, puis lance `RUN"MIDITEST` et le test 4. Tu dois entendre **do mi sol** toutes les 4 secondes.
5. **Avec le clavier.** Branche-le sur le module : do mi sol s'arrête, et le CPC joue tes notes.

📖 **[Le tutoriel complet](https://cpc-midi.slr-ai.com/fr/tutoriel.html)** détaille chaque étape, avec les vérifications et les pannes. Hors ligne, ouvre `docs/fr/tutoriel.html` après avoir téléchargé le dépôt.

## 🎹 MIDITEST

| ![Le menu de MIDITEST v1.2 : l'image du projet, puis les quatre tests](docs/assets/img/fr/menu.png) | ![Le test JOUER : 24 sons, la dernière note, la molette et un clavier de piano](docs/assets/img/fr/jouer.png) |
|---|---|
| **Le menu.** `1` à `4` lancent un test, `E` change d'entrée : BUSY ou cassette. | **4 JOUER.** Une note à la fois, 24 sons. Flèches, ou programmes 1 à 24. La molette de hauteur plie la note de ±2 demi-tons. |
| ![Le test SONDE : 84 fronts sur BUSY, aucun sur la cassette](docs/assets/img/fr/sonde.png) | ![Le test CAPTURE : 12 octets décodés sur BUSY, verdict OK](docs/assets/img/fr/capture.png) |
| **1 SONDE.** Le signal arrive-t-il ? Compte les fronts sur l'entrée cassette et sur BUSY. | **2 CAPTURE.** Est-il propre ? Enregistre 205 ms, décode les octets et donne un verdict. |
| ![Le tracé du signal : un accord de huit notes sur la ligne BUSY](docs/assets/img/fr/trace.png) | ![Le test RECEPTION : notes, modulation, molette et programme en clair](docs/assets/img/fr/reception.png) |
| **2 CAPTURE, touche `T`.** Le signal dessiné, bit par bit : ici un accord de huit notes. | **3 RECEPTION.** Que dit le clavier ? Affiche chaque message MIDI en clair. |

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

<a id="cassette"></a>

### 📼 Le montage par la prise cassette

> 🔴 **Ce montage ne marche pas.** Il est conservé parmi les essais : ne le construis pas pour jouer.

![Schéma du montage cassette, marqué « ne marche pas » : clavier MIDI, module 6N138 alimenté par un chargeur USB, prise TAPE du CPC 6128](docs/assets/img/cassette.png)

| De | Vers | |
|---|---|---|
| chargeur USB **5 V** | module **VCC** | 5 V |
| chargeur USB **0 V** | module **GND** | masse |
| module **GND** | CPC, prise TAPE **2** | masse |
| module **RX** | CPC, prise TAPE **4** (DATA IN), par 4,7 kΩ | les notes passent mal |

La prise TAPE est faite pour le son d'un magnétophone. Le même signal passe bien par BUSY, sur la prise imprimante. MIDITEST sait encore écouter la cassette : `E` au menu choisit cette entrée, et SONDE et CAPTURE montrent toujours les deux côte à côte.

## 🛠️ Fabriquer et tester

```bash
RASM=/chemin/rasm ./build.sh       # les trois disquettes (build.bat sous Windows)
pip install z80
python tools/test_miditest.py      # MIDITEST sur un CPC simulé (51 tests)
python tools/test_loader.py        # l'écran de chargement (6 tests)
python tools/test_promicro.py      # le firmware et toute la chaîne (20 tests, demande g++)
python tools/test_lang.py          # chaque écran, dans les trois langues (12 tests)
python tools/test_site.py          # le site et les README (17 tests)
python tools/gen_site.py           # refait les pages du site
```

## 📁 Organisation

| Dossier | Contenu |
|---|---|
| `promicro/` | le firmware du Pro Micro (Arduino) |
| `src/` | MIDITEST et son chargeur (assembleur Z80, rasm) |
| `build/` | les disquettes prêtes à l'emploi, une par langue |
| `docs/` | le site en trois langues, le carnet des expériences, les images |
| `tools/` | le CPC simulé, les tests, les traductions du programme (`lang.py`), et ce qui fabrique le site : pages, sons, vidéo, captures |

## 🗺️ La suite

Un **synthé chiptune** pour le CPC, joué depuis le clavier MIDI. Avec le fil STROBE, le CPC viendra chercher les notes quand il sera prêt.

Voir aussi [SEQ-16](https://github.com/ChristopheCruz/CPC-SEQ-16), le séquenceur chiptune, et [CPC DISK](https://github.com/ChristopheCruz/CPC-DISK), l'éditeur de disquettes.

## 📜 Licence

[MIT](LICENSE). Les polices du site (Press Start 2P, VT323) sont sous licence [OFL](docs/assets/fonts), comme celle de MIDITEST, tirée de Press Start 2P. Amstrad, Schneider, CPC et Arduino sont des marques de leurs propriétaires respectifs.
