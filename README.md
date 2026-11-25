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

MIDITEST reste l'outil de mise au point du montage.  Pendant qu'on joue, RECEPTION et
JOUER ne font que décoder (et jouer) : l'affichage, lent (firmware), attend 1 s sans
note (horloge F8 et time code F1 ignorés) et passe par une file dessinée par
morceaux, entre deux octets d'horloge.  Après 7 ms de silence, le décodage se
réaligne sur un début de message.

Jamais un demi-octet : pendant chaque traitement, la ligne est regardée
(macro `CHK`) et un octet qui commence est laissé passer en entier (compteur
Sautes) ; un octet décodé à moitié donnerait un faux statut qui, en statut
implicite, ferait perdre toutes les notes suivantes.  L'horloge F8 ne réveille
pas le traitement ; les messages système (F1 time code, SysEx) gardent le statut.
La ligne est regardée toutes les 31 µs au plus pendant les traitements
(`tools/gaps_miditest.py --instruments`), et au retour dans le récepteur une ligne
déjà active fait passer l'octet en entier.  Le firmware (LOW JUMP) réactive les
interruptions : elles sont recoupées après chaque appel (sinon l'interruption du
temps casse la réception et son balayage clavier fait croire à ESPACE).
Simulateur (interruptions modélisées), jeu rapide + horloge : 0 faux message,
5 à 10 % de messages manqués (notes arrivées pendant un traitement).

Récepteur : le start est vu 0 à 12 µs après le front, la lecture du bit 0
tombe au milieu du bit en moyenne, les bits suivants sont lus toutes les
32 µs, puis on attend le retour au repos (bit de stop) avant de guetter le
start suivant.  Tolérance mesurée sur le simulateur : vitesse de -5 % à +4 %
(norme MIDI : ±1 %), et encore -5,5 % à +1,5 % si les fronts montants
arrivent 5 µs en retard.

## Fabriquer et tester

```
RASM=/chemin/rasm PYTHON=python3 ./build.sh     (ou build.bat, RASM=tools\rasm.exe)
python tools/test_miditest.py                   (pip install z80)
```

`tools/test_miditest.py` fait tourner le vrai binaire sur un CPC simulé
(`tools/cpcsim.py`, durées des instructions du CPC en NOP) et lui présente un
signal MIDI au microseconde près : phases, vitesses, fronts lents, polarité
inversée, accords en statut implicite, capture, écrans des tests.

- `src/miditest.asm` : le programme (RASM)
- `src/periods.asm` : périodes de l'AY par note MIDI (`tools/gen_periods.py`)
- `tools/amsdsk.py`, `tools/cpcdisk.py`, `tools/cpcsim.py` : repris de SEQ-16
