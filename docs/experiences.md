# Carnet des expériences

Six essais, du 24 novembre au 22 décembre 2026, pour jouer sur un Amstrad CPC 6128 avec un clavier MIDI. Le dernier marche, et c'est celui du [tutoriel](https://cpc-midi.slr-ai.com/fr/tutoriel.html). Les autres sont gardés ici : chaque étape a son tag, avec le code et la disquette de l'époque.

| | Essai | Sur le vrai CPC | Code | Disquette |
|---|---|---|---|---|
| 1 | Le module directement sur le CPC | 🔴 rate souvent des notes | [`exp-1`](https://github.com/ChristopheCruz/CPC-MIDI/tree/exp-1) | [`.dsk`](https://github.com/ChristopheCruz/CPC-MIDI/raw/exp-1/build/miditest.dsk) |
| 2 | Décoder d'abord, afficher ensuite | 🟠 presque parfait | [`exp-2`](https://github.com/ChristopheCruz/CPC-MIDI/tree/exp-2) | [`.dsk`](https://github.com/ChristopheCruz/CPC-MIDI/raw/exp-2/build/miditest.dsk) |
| 3 | Huit sons chiptune | 🔴 beaucoup d'erreurs | [`exp-3`](https://github.com/ChristopheCruz/CPC-MIDI/tree/exp-3) | [`.dsk`](https://github.com/ChristopheCruz/CPC-MIDI/raw/exp-3/build/miditest.dsk) |
| 4 | Lire les octets même pendant le traitement | 🔴 ne marche pas | [`exp-4`](https://github.com/ChristopheCruz/CPC-MIDI/tree/exp-4) | [`.dsk`](https://github.com/ChristopheCruz/CPC-MIDI/raw/exp-4/build/miditest.dsk) |
| 5 | MIDITEST v1.1, retour à ce qui marchait | 🟠 limité en jeu rapide (simulation) | [`exp-5`](https://github.com/ChristopheCruz/CPC-MIDI/tree/exp-5) | [`.dsk`](https://github.com/ChristopheCruz/CPC-MIDI/raw/exp-5/build/miditest.dsk) |
| 6 | Un Pro Micro entre le module et le CPC | 🟢 **ça marche** | [`v1.1`](https://github.com/ChristopheCruz/CPC-MIDI/tree/v1.1) | [release](https://github.com/ChristopheCruz/CPC-MIDI/releases/tag/v1.1) |

## 1. Le module directement sur le CPC

*24 novembre · tag `exp-1`*

**L'idée.** Le CPC n'a pas de liaison série. MIDITEST lit donc le signal bit par bit, à 31 250 bauds : un bit dure 32 µs, soit 32 NOP. Le module 6N138 peut entrer par la prise cassette (DATA IN, port B du PPI, bit 7) ou par la ligne BUSY de la prise imprimante (bit 6).

**Le résultat.** Des notes sortent par BUSY, mais beaucoup de Note On et de Note Off manquent. Par la prise cassette, ça ne marche pas.

**La cause.** Afficher un message par le firmware prend 10 à 60 ms, et le CPC n'écoute pas pendant ce temps.

**Ce qu'on a appris.** BUSY est la bonne entrée. Il ne faut jamais afficher pendant qu'on joue.

### Le montage cassette

> 🔴 **Ce montage ne marche pas.** Il est conservé ici parmi les essais : ne le construis pas pour jouer.

![Schéma du montage cassette, marqué « ne marche pas » : clavier MIDI, module 6N138 alimenté par un chargeur USB, prise TAPE du CPC 6128](assets/img/cassette.png)

Le module est alimenté par un chargeur USB, sa masse va sur la broche 2 de la prise TAPE, et sa sortie RX sur la broche 4 (DATA IN), par une résistance de 4,7 kΩ. La prise TAPE est faite pour le son d'un magnétophone, et les documents ne disent pas comment son entrée réagit à un signal comme le MIDI ; la cause exacte n'a pas été cherchée. MIDITEST sait encore l'écouter, pour les curieux : `E` au menu choisit cette entrée, et SONDE et CAPTURE montrent toujours les deux côte à côte.

## 2. Décoder d'abord, afficher ensuite

*25 novembre · tag `exp-2`*

**L'idée.** Pendant qu'on joue, le programme ne fait que décoder et jouer. L'écran attend 1 seconde de silence.

**Le résultat.** Plus de notes ratées, sauf en jeu très rapide. Ce récepteur est resté la base de tout ce qui marche ensuite.

**Ce qu'on a appris.** Le temps passé à autre chose qu'écouter est le vrai ennemi.

## 3. Huit sons chiptune

*25 novembre · tag `exp-3`, puis deux corrections ([456d0c3](https://github.com/ChristopheCruz/CPC-MIDI/commit/456d0c3), [a5a7836](https://github.com/ChristopheCruz/CPC-MIDI/commit/a5a7836))*

**L'idée.** Huit instruments, choisis aux flèches ou par changement de programme. Comme le clavier envoie son horloge en permanence, il n'y a jamais de vrai silence : l'écran se dessine par morceaux entre deux tops d'horloge.

**Le résultat.** Beaucoup d'erreurs, un jeu difficile, et un programme qui revient tout seul au menu.

**Les causes.** Il y en avait deux :

- **Des octets lus à moitié.** Un octet qui arrive pendant un traitement est lu à partir de son milieu, et donne un faux statut (E5 au lieu de 90, par exemple). Un clavier qui n'envoie son statut qu'une fois (statut implicite) perd alors toutes les notes suivantes.
- **Des interruptions réveillées.** Chaque appel au firmware réactive les interruptions (« LOW JUMP », SOFT968, chapitre 11). L'interruption du temps casse la lecture des bits, et son balayage du clavier fait croire à un appui sur ESPACE.

**Ce qu'on a appris.** Couper les interruptions après chaque appel au firmware. Laisser passer en entier un octet qu'on n'a pas vu commencer, plutôt que d'en lire la moitié.

## 4. Lire les octets même pendant le traitement

*25 novembre · tag `exp-4`*

**L'idée.** Ne plus rien perdre, tout en logiciel. Le code du traitement est parsemé de lectures de la ligne, toutes les 20 µs au plus, et décode sur place tout octet qui commence.

**Le résultat.** Parfait sur le CPC simulé : 0 message perdu. **Sur le vrai CPC, ça ne marche pas.** La cause n'a pas été trouvée.

**Ce qu'on a appris.** Une simulation parfaite ne prouve rien. Il faut repartir de ce qui marche sur la vraie machine, et changer peu de choses à la fois.

## 5. MIDITEST v1.1, retour à ce qui marchait

*25 novembre · tag `exp-5`*

**L'idée.** Reprendre le récepteur de l'étape 2 sans y toucher, avec les huit sons et des garde-fous : un octet commencé pendant un traitement passe en entier (compteur Sautes), et un faux statut ne fait plus perdre la suite.

**Le résultat, en simulation** (8 parties de 2 secondes de jeu aléatoire par cas) :

| Jeu | Étape 2 | v1.1 |
|---|---|---|
| une note toutes les 60 ms + time code | 5,5 % perdus, 0 faux | 8 % perdus, 0 faux |
| une note toutes les 25 ms + time code | 5 % perdus, 5 faux | 5,3 % perdus, 0 faux |
| une note toutes les 60 ms + horloge | 27,5 % perdus, 48 faux | 12 % perdus, 0 faux |
| une note toutes les 25 ms + horloge | 62 % perdus, 202 faux | 15 % perdus, 0 faux |

Le clavier simulé est plus sévère que le vrai : l'étape 2 marchait mieux que ça sur le CPC.

**Ce qu'on a appris.** Plus aucune fausse note, mais un message qui arrive pendant le traitement du précédent reste perdu. Il faut un composant qui écoute en permanence.

## 6. Un Pro Micro entre le module et le CPC

*22 décembre · tag `v1.1`, [release](https://github.com/ChristopheCruz/CPC-MIDI/releases/tag/v1.1)*

**L'idée.** Le Pro Micro reçoit le MIDI avec une vraie liaison série, jette l'horloge, garde les notes en mémoire et les envoie une par une sur BUSY. MIDITEST v1.1 ne change pas.

**Le bon rythme.** Il a été mesuré sur le CPC simulé :

| Après le dernier octet | Ce que fait le CPC | Ce que fait le Pro Micro |
|---|---|---|
| de 0 à 2 ms | il attend 0,45 ms, puis traite le message | il se tait |
| de 2 à 6 ms | il écoute | il peut envoyer |
| au-delà de 6 ms | il lit peut-être son clavier | un octet de réveil, 2 ms de pause, puis la note |
| au-delà de 0,9 s | il dessine peut-être son écran | douze octets de réveil, 5 ms de pause, puis la note |

L'octet de réveil est un statut Note Off sans données (80) : il n'a aucun effet, et la ligne reste à 0 pendant 80 % de sa durée, assez pour interrompre l'affichage.

**Le résultat.** Ça marche. Compteurs du Pro Micro après l'essai : **7 294 messages reçus du clavier, aucun perdu**, et 19 595 tops d'horloge jetés. En simulation, 5 912 messages arrivent tous jusqu'à MIDITEST, y compris quand on rejoue pendant l'affichage.

**La surprise.** Les compteurs l'ont montré : le clavier de l'essai n'envoie pas de time code, seulement une horloge à 120 BPM.

**La limite connue.** Pendant les 0,2 s qui suivent un changement de programme, une note sur trente environ peut manquer : MIDITEST déplace son repère à l'écran. La v1.2 l'a supprimée.

## Ensuite : MIDITEST v1.2

*23 décembre · tag `v1.2`, [release](https://github.com/ChristopheCruz/CPC-MIDI/releases/tag/v1.2)*

**Ce qui change.** L'image du projet au lancement et en haut du menu, un affichage dans le même style, 24 sons au lieu de 8, et la molette de hauteur. Le récepteur, le décodeur MIDI et le firmware du Pro Micro sont ceux de la v1.1 : le code machine est le même.

**L'idée.** Le firmware du CPC est trop lent pour dessiner pendant qu'on joue. MIDITEST écrit donc lui-même dans la mémoire vidéo, par petits bouts, dans les 2 ms que le Pro Micro laisse après chaque message. Chaque appel ne fait qu'une chose longue : une note, un pas du son, la molette, ou un ou deux caractères.

**Le résultat, en simulation.** Un message est toujours traité en moins de 1,4 ms, un silence en moins de 1 ms. **36 472 messages, aucun perdu** : jeu très rapide, molette, changements de son, reprise pendant l'affichage. Une bonne moitié est passée par l'émulateur Caprice32, avec les ROM d'origine du CPC 6128. Sur les mêmes changements de programme, la v1.1 en perdait 155 sur 5 646.

**Un défaut trouvé au passage.** MIDITEST dessine ses compteurs après une seconde de silence. Si le réveil du Pro Micro commençait pile pendant le dernier appel d'avant, long d'un dixième de milliseconde environ, le CPC le sautait, croyait la ligne calme, dessinait, et ratait la note. La v1.1 l'avait aussi. La v1.2 ne dessine plus quand un octet vient d'être sauté.

**Trois disquettes.** Le même programme existe en français, en anglais et en espagnol. Seuls les textes changent : le code reste aux mêmes adresses, et le récepteur est le même à l'octet près.

**Ce qui reste.** `RETURN` redessine les compteurs d'un coup : une note peut manquer si on joue à ce moment-là.

## Les outils de mesure

- **`tools/cpcsim.py`** : un CPC simulé (Z80, PPI, AY, durées des instructions en NOP, interruptions du firmware), repris de [SEQ-16](https://github.com/ChristopheCruz/CPC-SEQ-16).
- **`tools/test_miditest.py`** : MIDITEST face à un signal MIDI au microseconde près.
- **`tools/promicro_hote.cpp`, `tools/test_promicro.py`** : le firmware du Pro Micro compilé pour le PC, puis toute la chaîne jusqu'à MIDITEST.
- **`tools/lang.py`, `tools/test_lang.py`** : les traductions de MIDITEST, et la vérification de chaque écran dans les trois langues.
- **`tools/ay_render.py`, `tools/gen_sounds.py`, `tools/make_video.py`** : le son de la puce refait à partir de ce que MIDITEST lui envoie, pour écouter les 24 sons sur le [site](https://cpc-midi.slr-ai.com/fr/#sounds).
- **`docs/archives/banc-essai.html`** : le guide des étapes 1 à 5, avec les branchements directs sur la cassette (qui ne marche pas) et sur BUSY.
