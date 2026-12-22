# MIDI CPC

Piloter le son d'un Amstrad CPC 6128 depuis un clavier maître MIDI, avec un
module MIDI IN à optocoupleur 6N138 (broches VCC GND RX TX) et une réception
à 31 250 bauds entièrement logicielle : 1 bit = 32 µs = 32 NOP.

## Branchement

| Module | CPC |
|---|---|
| VCC | +5 V (bloc USB) |
| GND | masse : prise TAPE broche 2 et/ou une masse de la prise imprimante |
| RX  | **CASSETTE** : prise TAPE broche 4 (DATA IN, PPI port B bit 7) |
|     | **BUSY** : prise imprimante broche 11 (PPI port B bit 6) |
| TX  | rien (sortie MIDI, pour plus tard) |

Les deux entrées peuvent être reliées en même temps : MIDITEST les compare.

### Avec un Pro Micro entre le module et le CPC

Relié directement, le CPC perd les messages qui arrivent pendant qu'il en traite
un autre.  Un Pro Micro (ATmega32U4, version 5 V / 16 MHz) les reçoit à sa place,
jette l'horloge et le time code, et les lui envoie un par un, au rythme du
récepteur de MIDITEST v1.1, qui reste tel quel.

| De | Vers |
|---|---|
| Pro Micro VCC, GND | module VCC, GND |
| module RX | Pro Micro RXI (broche 0) |
| Pro Micro GND | masse de la prise imprimante (19 à 26) |
| Pro Micro TXO (broche 1), par 470 Ω | prise imprimante broche 11 (BUSY), à la place du fil direct |
| prise imprimante broche 1 (STROBE), par 470 Ω | Pro Micro broche 2 (facultatif, pour plus tard) |

- Programme : `promicro/promicro.ino`, carte « Arduino Leonardo » dans l'IDE Arduino.
- Schéma, montage pas à pas et pannes : `docs/montage-pro-micro.html`.
- Sans clavier, le Pro Micro joue do mi sol toutes les 4 s dans le test 4 (JOUER).
- Alimenter le Pro Micro avant de lancer un test : MIDITEST mesure le niveau de
  repos de la ligne à ce moment-là.
- Le compteur Sautes peut monter : ce sont les octets de réveil, pas des notes.
- Limite connue : dans les 0,2 s qui suivent un changement de programme, environ une
  note sur 30 peut manquer (MIDITEST déplace son repère à l'écran).

Essayé sur le vrai CPC le 22 décembre 2026 : ça marche (7 294 messages reçus du
clavier, aucun perdu par le Pro Micro).  En simulation : 5 912 messages en 132 parties
(jeu très rapide avec horloge et time code, reprise pendant l'affichage), aucun perdu
jusqu'à MIDITEST, aucun faux.

## MIDITEST

`build/miditest.dsk`, puis sur le CPC : `RUN"MIDITEST`

1. **SONDE** : niveau et fronts des deux entrées, en direct.
2. **CAPTURE** : 205 ms enregistrés toutes les 8 µs au premier front, puis
   niveau de repos, fronts, impulsions les plus courtes, octets décodés,
   erreurs de trame, verdict (RIEN / OK / BRUIT / DEFORME), messages, trace.
3. **RECEPTION** : octets et messages MIDI en direct (Note On/Off, contrôleurs,
   programme, pitch bend ; FE et F8 comptés).
4. **JOUER** : 8 sons chiptune (CARRE, OCTAVE, CHORUS, BUZZER, TRIANGLE, SYNC,
   PINCE, BRUIT), choisis aux flèches haut/bas ou par le programme 1 à 8 du
   clavier maître ; une voix (chaque note remplace la précédente).

`E` choisit l'entrée des tests 2 à 4 : **BUSY par défaut** (sur le montage réel, la prise
cassette marche mal, le port imprimante bien).  Dans RECEPTION et JOUER, l'écran se
met à jour après 1 s de silence, ou tout de suite avec `RETURN` (ou `ENTER`) : relié
directement, un clavier qui envoie son horloge ne laisse jamais de silence.  `ESPACE` revient au menu.

MIDITEST reste l'outil de mise au point du montage.

## Version 1.1 : retour au récepteur de la v1

La version « 100 % logicielle » qui lisait les octets même pendant le traitement
(commit 4770b1d) ne marchait pas sur le vrai CPC, alors que la première version
(d14191d) marchait presque parfaitement.  La v1.1 repart de celle-ci.

- **Récepteur de la v1** : la ligne est lue toutes les 8 à 12 µs, le start vu 0 à
  12 µs après le front, le bit 0 lu au milieu en moyenne, puis un bit toutes les
  32 µs et le retour au repos (bit de stop) ; les octets vont dans un anneau de 256
  octets.  Le traitement (analyse, son, touches) n'est appelé qu'après 0,45 ms de
  silence, puis toutes les 7 ms.
- **Ajouts** : les 8 sons de JOUER (3 à 5 écritures dans l'AY par note, aussi court
  que la v1) ; `RETURN` / `ENTER` pour afficher sans attendre un silence ; les
  interruptions recoupées après chaque affichage (le firmware les réactive :
  l'interruption du temps casse la réception, et son balayage du clavier fait croire
  à ESPACE).
- **Collisions** : le CPC ne regarde pas la ligne pendant un traitement, un octet
  qui y commence ne peut pas être lu.  La v1 le lisait à partir de son milieu :
  faux statut, et sans time code toutes les notes suivantes étaient perdues ou
  fausses.  La v1.1 :
  - ligne déjà active au retour du traitement : l'octet passe en entier (0,34 ms
    de repos vérifié), compteur **Sautes** ;
  - erreur de trame : même attente, et un repère (#FD, jamais envoyé par un
    clavier) fait reprendre au décodeur le dernier statut qui a donné un message
    complet ;
  - F1 à F7 (time code...) gardent le statut implicite, leurs données sont
    sautées : un faux F3 ne fait plus perdre toutes les notes.

Mesures sur le simulateur (interruptions modélisées), 8 parties de 2 s de jeu
aléatoire par cas, statut implicite :

| Jeu au clavier | v1 | v1.1 |
|---|---|---|
| une note toutes les 60 ms + time code | 5,5 % manqués, 0 faux | 8 % manqués, 0 faux |
| une note toutes les 25 ms + time code | 5 % manqués, 5 faux | 5,3 % manqués, 0 faux |
| une note toutes les 60 ms + horloge seule | 27,5 % manqués, 48 faux | 12 % manqués, 0 faux |
| une note toutes les 25 ms + horloge seule | 62 % manqués, 202 faux | 15 % manqués, 0 faux |

C'est la limite de ce récepteur : un message qui arrive pendant le traitement du
précédent est perdu.  Un clavier qui envoie du time code renvoie son statut toutes les
10 ms, ce qui limite les dégâts ; celui du montage n'envoie que l'horloge (120 BPM,
mesuré par le Pro Micro).  Ne plus rien perdre demande soit de lire la ligne
pendant le traitement (essayé : ne marche pas sur le vrai CPC), soit un
microcontrôleur qui reçoit le MIDI et le garde en mémoire (le Pro Micro, plus haut).

Tolérance du récepteur : clavier jusqu'à 5 % plus rapide ou 4 % plus lent (norme
MIDI : ±1 %) ; avec des fronts montants en retard de 5 µs (6N138 lent), de 5,5 %
plus rapide à 2 % plus lent.

## Fabriquer et tester

```
RASM=/chemin/rasm PYTHON=python3 ./build.sh     (ou build.bat, RASM=tools\rasm.exe)
python tools/test_miditest.py                   (pip install z80)
python tools/test_promicro.py                   (g++ et z80)
```

`tools/test_miditest.py` (32 tests) fait tourner le vrai binaire sur un CPC
simulé (`tools/cpcsim.py`, durées des instructions du CPC en NOP, interruptions
du firmware) et lui présente un signal MIDI au microseconde près : phases,
vitesses, fronts lents, polarité inversée, accords en statut implicite, jeu
rapide avec horloge ou time code, capture, écrans des tests.

`tools/test_promicro.py` (17 tests) compile le croquis du Pro Micro pour le PC avec
une horloge simulée (`tools/promicro_hote.cpp`) : filtrage, rythme d'envoi, puis la
chaîne complète jusqu'à MIDITEST sur le CPC simulé.

- `src/miditest.asm` : le programme (RASM)
- `promicro/promicro.ino` : le programme du Pro Micro (Arduino)
- `src/periods.asm` : périodes de l'AY par note MIDI (`tools/gen_periods.py`)
- `tools/amsdsk.py`, `tools/cpcdisk.py`, `tools/cpcsim.py` : repris de SEQ-16
