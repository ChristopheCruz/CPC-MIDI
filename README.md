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
cassette marche mal, le port imprimante bien). `ESPACE` revient au menu.

MIDITEST reste l'outil de mise au point du montage.

## Réception sans perte, 100 % logicielle

- **Au repos**, le récepteur (`rx_run`) lit la ligne toutes les 8 à 12 µs : le start
  est vu 0 à 12 µs après le front, la lecture du bit 0 tombe au milieu du bit en
  moyenne, les bits suivants sont lus toutes les 32 µs, puis on attend le retour
  au repos (bit de stop).  Les octets vont dans un anneau de 256 octets.
- **Pendant un traitement** (analyse du message, son, touches du CPC), le code est
  parsemé de la macro `POLL` (9 µs) : la ligne est lue toutes les 20 µs au plus.
  Dès qu'un start apparaît, `rx_in` décode l'octet sur place (bit 0 lu 6 à 26 µs
  après son début), le range dans l'anneau, guette 60 µs un octet collé, puis rend
  la main au traitement.  Les écritures dans l'AY passent par une liste de
  registres envoyée avec un `POLL` tous les deux `OUT`.
- **Passages sourds** : seuls l'affichage (firmware, après 1 s sans note, par
  morceaux de 8 caractères) et le changement d'instrument ne regardent pas la
  ligne.  Ils finissent par 0,36 ms de silence vérifié : jamais un demi-octet (un
  octet décodé à moitié donnerait un faux statut qui, en statut implicite, ferait
  perdre toutes les notes suivantes).  Un octet coupé est compté dans Sautes.
- L'horloge F8 ne réveille pas le traitement ; les messages système (F1 time code,
  SysEx) gardent le statut.  Après 7 ms de silence, le décodage se réaligne sur un
  début de message.
- Le firmware (LOW JUMP) réactive les interruptions : elles sont recoupées après
  chaque appel (sinon l'interruption du temps casse la réception et son balayage
  clavier fait croire à ESPACE).

Mesures sur le simulateur (interruptions modélisées) :

- `tools/gaps_miditest.py --instruments` : au plus 20 µs entre deux lectures de la
  ligne pendant les traitements de RECEPTION et de JOUER, pour les 8 sons (23 µs
  juste après un octet lu par `rx_in`).
- Jeu normal, rapide, très rapide, avec horloge F8 ou time code : **0 message
  manqué, 0 faux, 0 erreur de trame** (la version précédente manquait 5 à 10 % des
  messages arrivés pendant un traitement).
- Récepteur au repos : clavier jusqu'à 4 % plus rapide ou 4 % plus lent (norme
  MIDI : ±1 %) ; avec des fronts montants en retard de 5 µs (6N138 lent), de 3,5 %
  plus rapide à 2,5 % plus lent.
- Jeu très rapide avec horloge et time code (octets lus pendant les traitements) :
  aucun message perdu de 2 % plus rapide à 3 % plus lent ; avec des fronts
  montants en retard de 4 µs, de 3 % plus rapide à 1 % plus lent ; de 6 µs, de 3 %
  plus rapide à la vitesse exacte.

## Fabriquer et tester

```
RASM=/chemin/rasm PYTHON=python3 ./build.sh     (ou build.bat, RASM=tools\rasm.exe)
python tools/test_miditest.py                   (pip install z80)
python tools/gaps_miditest.py --instruments     (écarts entre lectures de la ligne)
```

`tools/test_miditest.py` (30 tests) fait tourner le vrai binaire sur un CPC
simulé (`tools/cpcsim.py`, durées des instructions du CPC en NOP, interruptions
du firmware) et lui présente un signal MIDI au microseconde près : phases,
vitesses, fronts lents, polarité inversée, accords en statut implicite, jeu
rapide avec horloge ou time code, capture, écrans des tests.

- `src/miditest.asm` : le programme (RASM)
- `src/periods.asm` : périodes de l'AY par note MIDI (`tools/gen_periods.py`)
- `tools/amsdsk.py`, `tools/cpcdisk.py`, `tools/cpcsim.py` : repris de SEQ-16
