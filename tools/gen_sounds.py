"""gen_sounds.py : les 24 sons de MIDITEST, à écouter sur le site.

Un petit air par son, tous du domaine public ou écrits pour l'occasion.  Rien
n'est imité : les notes passent par le programme du Pro Micro (compilé pour le
PC), puis par MIDITEST dans le CPC simulé, et tools/ay_render.py refait le son
à partir des valeurs envoyées à la puce.

    python tools/gen_sounds.py            # docs/assets/audio/01.mp3 à 24.mp3
    python tools/gen_sounds.py 5 14       # seulement ceux-là

et docs/assets/audio/notes.js, l'heure de chaque note, pour allumer les touches
du piano de la page.  Il faut le paquet z80, numpy, g++ et ffmpeg.
"""
import concurrent.futures
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

OUT = os.path.join(ROOT, "docs", "assets", "audio")
DEBUT = 40.0                                  # ms de silence avant la première note
NOTES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


class Air:
    """Un air : tempo (temps par minute), notes, part de la durée où la touche
    est tenue, durée laissée à la fin (ms), et la molette [(temps, -1 à 1)].

    Une note s'écrit « C#4:1.5!90 » : hauteur (C4 = do du milieu, 60), durée en
    temps, vélocité si elle change.  « .:1 » est un silence."""

    def __init__(self, tempo, notes, tenue=0.9, fin=350, velocite=112, molette=()):
        self.tempo, self.tenue, self.fin = tempo, tenue, fin
        self.molette = molette
        self.notes = []                       # (début ms, fin ms, note, vélocité)
        t, v, ms = 0.0, velocite, 60_000.0 / tempo
        for mot in notes.split():
            if mot == "|":
                continue
            m = re.fullmatch(r"(?:([A-G])([#b]?)(\d)|\.):([\d.]+)(?:!(\d+))?", mot)
            if not m:
                raise ValueError(mot)
            duree = float(m[4])
            v = int(m[5] or v)
            if m[1]:
                n = 12 * (int(m[3]) + 1) + NOTES[m[1]] + {"#": 1, "b": -1, "": 0}[m[2]]
                self.notes.append((DEBUT + t * ms, DEBUT + (t + duree * tenue) * ms, n, v))
            t += duree
        self.duree = DEBUT + t * ms + fin     # ms

    def evenements(self, t0=0.0, canal=0):
        """Les octets envoyés par le clavier [(µs, octet)]."""
        ms = 60_000.0 / self.tempo
        m = [(a, 1, (0x90 | canal, n, v)) for a, _, n, v in self.notes]
        m += [(b, 0, (0x80 | canal, n, 0)) for _, b, n, _ in self.notes]
        avant = None
        for (ta, va), (tb, vb) in zip(self.molette, self.molette[1:]):
            t = ta
            while t <= tb:                    # une position toutes les 15 ms
                x = round(8192 + 8191 * (va + (vb - va) * (t - ta) / (tb - ta)))
                if x != avant:
                    m.append((DEBUT + t * ms, 2, (0xE0 | canal, x & 127, x >> 7)))
                    avant = x
                t += 15 / ms
        out, libre = [], 0.0
        for t, _, data in sorted(m):
            t = max(t0 + t * 1000, libre)
            out += [(t + 320 * i, o) for i, o in enumerate(data)]
            libre = t + 320 * len(data)
        return out


# Un air par son, dans l'ordre de MIDITEST.
AIRS = [
    # 1 Carré : Beethoven, Ode à la joie ; la vélocité fait le volume
    Air(172, "E4:1!60 E4:1!66 F4:1!74 G4:1!84 | G4:1!94 F4:1!104 E4:1!114 D4:1!122 | "
             "C4:1!120 C4:1!112 D4:1!104 E4:1!96 | E4:1.5!100 D4:.5!84 D4:2!76"),
    # 2 Octave : Rossini, Guillaume Tell
    Air(160, "G4:.25 G4:.25 G4:.5 G4:.25 G4:.25 G4:.5 | G4:.25 G4:.25 C5:.5 D5:.5 E5:.5 | "
             "G4:.25 G4:.25 G4:.5 G4:.25 G4:.25 C5:.5 | E5:.25 E5:.25 D5:.5 B4:.5 G4:.5 | "
             "G4:.25 G4:.25 G4:.5 G4:.25 G4:.25 G4:.5 | G4:.25 G4:.25 C5:.5 D5:.5 E5:.5 | "
             "C5:.25 E5:.25 G5:1.25 F5:.25 E5:.25 D5:.25 | C5:.5 E5:.5 C5:.5", tenue=0.8),
    # 3 Chorus : Greensleeves
    Air(270, "A4:1 | C5:2 D5:1 E5:1.5 F5:.5 E5:1 | D5:2 B4:1 G4:1.5 A4:.5 B4:1 | "
             "C5:2 A4:1 A4:1.5 G#4:.5 A4:1 | B4:2 G#4:1 E4:3", tenue=0.97),
    # 4 Buzzer : une basse qui grogne ; en sol, où l'enveloppe est la plus juste
    Air(126, "G2:.5 G2:.5 G3:.5 G2:.5 F2:.5 G2:.5 Bb2:.5 C3:.5 | "
             "G2:.5 G2:.5 G3:.5 G2:.5 D3:.5 C3:.5 Bb2:.5 F2:.5 | G2:1.5", tenue=0.8),
    # 5 Triangle : Frère Jacques ; en mi, pour la même raison
    Air(208, "E2:1 F#2:1 G#2:1 E2:1 | E2:1 F#2:1 G#2:1 E2:1 | G#2:1 A2:1 B2:2 | G#2:1 A2:1 B2:2", tenue=0.85),
    # 6 Sync : Bach, Toccata et fugue en ré mineur
    Air(84, "A4:.14 G4:.14 A4:1.6 .:.3 G4:.18 F4:.18 E4:.18 D4:.18 C#4:.6 D4:1.4 .:.3 | "
            "A3:.14 G3:.14 A3:1.2 .:.2 E3:.35 F3:.35 C#3:.35 D3:1.4", tenue=0.97),
    # 7 Pincé : Bach, premier prélude du Clavier bien tempéré
    Air(118, "C4:.25!118 E4:.25!96 G4:.25 C5:.25 E5:.25 G4:.25 C5:.25 E5:.25 | "
             "C4:.25!118 D4:.25!96 A4:.25 D5:.25 F5:.25 A4:.25 D5:.25 F5:.25 | "
             "B3:.25!118 D4:.25!96 G4:.25 D5:.25 F5:.25 G4:.25 D5:.25 F5:.25 | "
             "C4:.25!118 E4:.25!96 G4:.25 C5:.25 E5:.25 G4:.25 C5:.25 E5:.25 | C4:1!118", fin=900),
    # 8 Bruit : un rythme ; la hauteur de la note fait le grain
    Air(120, "C3:.5!124 C6:.25!80 C6:.25 C5:.5!118 C6:.25!80 C6:.25 | "
             "C3:.25!124 C3:.25 C6:.25!80 C6:.25 C5:.5!118 C6:.25!80 C6:.25 | "
             "C3:.5!124 C6:.25!80 C6:.25 C5:.5!118 C6:.25!80 C6:.25 | "
             "C5:.25!118 C5:.25 C5:.25 C5:.25 C3:1!124"),
    # 9 Vibrato : Tchaïkovski, Le Lac des cygnes ; la molette amène la dernière note
    Air(112, "E5:2 A4:.5 B4:.5 C5:.5 D5:.5 | E5:1.5 C5:.5 E5:1.5 C5:.5 | D5:2.6", tenue=0.98,
        molette=[(0, 0), (8.35, 0), (8.6, 1), (10.4, 1), (10.45, 0), (10.6, 0)]),
    # 10 Écho : Satie, Gymnopédie n° 1
    Air(92, "F#5:1 A5:1 | G5:1 F#5:1 C#5:1 | B4:1 C#5:1 D5:1 | A4:2", tenue=0.5, fin=1300),
    # 11 Basse : une ligne funk
    Air(112, "C2:.5 C3:.25 .:.25 C3:.25 Bb2:.5 G2:.25 | Bb2:.5 C3:.5 .:.25 C2:.25 Eb2:.25 E2:.25 | "
             "C2:.5 C3:.25 .:.25 C3:.25 Bb2:.5 G2:.25 | F2:.5 F#2:.5 G2:.5 Bb2:.5 | C2:1.5", tenue=0.85),
    # 12 Orgue : Amazing Grace
    Air(126, "G3:1 | C4:2 E4:.5 C4:.5 | E4:2 D4:1 | C4:2 A3:1 | G3:3", tenue=0.97),
    # 13 Cordes : Dvořák, Symphonie du Nouveau Monde, largo
    Air(76, "E4:.75 G4:.25 G4:1 | E4:.75 D4:.25 C4:1 | D4:.75 E4:.25 G4:.75 E4:.25 | D4:2", tenue=0.98, fin=900),
    # 14 Cloche : le carillon de Westminster
    Air(126, "E5:1 C5:1 D5:1 G4:2 | G4:1 D5:1 E5:1 C5:2", fin=1200),
    # 15 Quinte : Beethoven, Cinquième symphonie
    Air(156, "G3:.5 G3:.5 G3:.5 Eb3:2.5 .:.5 | F3:.5 F3:.5 F3:.5 D3:3.5", tenue=0.9),
    # 16 Majeur : do, fa, sol
    Air(132, "C4:1 C4:.5 C4:1 F4:.5 F4:1 | G4:1 G4:.5 G4:1 F4:.5 F4:.5 G4:.5 | "
             "C4:1 C4:.5 C4:1 F4:.5 F4:1 | G4:.5 G4:.5 C4:2", tenue=0.75),
    # 17 Mineur : Chopin, Marche funèbre
    Air(92, "A3:1 A3:.75 A3:.25 A3:1 | C4:.75 B3:.25 B3:.75 A3:.25 | A3:.75 G#3:.25 A3:2", tenue=0.88),
    # 18 Arpège : la suite d'accords de toutes les intros
    Air(140, "C4:1.5 C4:.5 | G4:1.5 G4:.5 | F4:1.5 F4:.5 | Bb4:.5 F4:.5 G4:1 | C5:2", tenue=0.93),
    # 19 Arpège mineur
    Air(140, "A3:1.5 A3:.5 | D4:1.5 D4:.5 | E4:1.5 D4:.5 | C4:1 E4:1 | A4:2", tenue=0.93),
    # 20 Arpège d'octave : une basse de danse
    Air(132, "A2:.5 A2:.5 A2:.5 C3:.5 | D3:.5 D3:.5 E3:.5 D3:.5 | F2:.5 F2:.5 F2:.5 A2:.5 | "
             "G2:.5 G2:.5 B2:.5 G2:.5 | A2:2", tenue=0.9),
    # 21 Laser
    Air(120, "C5:.5 C5:.5 G4:1 | E5:.25 E5:.25 E5:.25 E5:.25 C4:1.5 | C5:.5 G5:.5 C5:1.5", tenue=0.9),
    # 22 Pièce
    Air(126, "B4:1.5 B4:1.5 B4:1 | G4:.5 A4:.5 B4:.5 C5:.5 D5:.5 E5:.5 F#5:.5 G5:1.5", fin=500),
    # 23 Sirène : une note tenue, puis une autre
    Air(60, "C5:3 G4:2", tenue=0.98),
    # 24 Batterie : une percussion par touche
    Air(116, "C3:.5!124 F#3:.25!90 F#3:.25 D3:.5!120 F#3:.5!90 | "
             "C3:.25!124 C3:.25 F#3:.25!90 F#3:.25 D3:.5!120 A#3:.5!100 | "
             "C3:.5!124 F#3:.25!90 F#3:.25 D3:.5!120 D#3:.25!110 D#3:.25 | "
             "D3:.25!120 D3:.25 A3:.25 A3:.25 G3:.25 G3:.25 F3:.25 F3:.25 | B3:1.5!127", fin=600),
]


def jouer(air, son, exe=None):
    """L'air joué par MIDITEST -> (écritures de l'AY, instant du début en µs)."""
    import test_miditest as M
    import test_promicro as P
    duree = int(air.duree * 1000)
    sortie, _ = P.pro_micro(air.evenements(), duree, exe=exe)
    cpc = M.MidiCPC()
    t0 = cpc.start_test("4", son)
    cpc.lines[6] = M.Line([(t0 + t, o) for t, o in sortie])
    cpc.run_to(t0 + duree)
    if cpc.var("RX_ERRS", 2):
        raise RuntimeError("son %d : erreurs de réception" % (son + 1))
    return cpc.ay_writes, t0


def son_brut(numero, exe=None):
    """Le son n° 1 à 24, en float32 à 44,1 kHz."""
    import ay_render
    air = AIRS[numero - 1]
    w, t0 = jouer(air, numero - 1, exe)
    return ay_render.render(w, int(air.duree * 1000), t0)


def notes_js():
    """[[début, fin, note], ...] en ms, pour chaque son."""
    lignes = [json.dumps([[round(a), round(b), n] for a, b, n, _ in air.notes], separators=(",", ":"))
              for air in AIRS]
    return ("// Écrit par tools/gen_sounds.py : [début ms, fin ms, note] pour chacun des 24 sons.\n"
            "window.CPC_NOTES=[\n" + ",\n".join(lignes) + "\n];\n")


def ecrire_mp3(chemin, pcm, gain):
    import numpy as np
    import ay_render
    n = len(pcm)
    x = pcm * gain
    x[:220] *= np.linspace(0, 1, 220)         # ni clic au début, ni à la fin
    x[n - 2205:] *= np.linspace(1, 0, 2205)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "f32le", "-ar", str(ay_render.RATE), "-ac", "1",
                    "-i", "-", "-map_metadata", "-1", "-c:a", "libmp3lame", "-q:a", "5", chemin],
                   input=x.astype("<f4").tobytes(), check=True)


def main(args):
    import numpy as np
    import test_promicro as P
    numeros = [int(a) for a in args] or list(range(1, 25))
    os.makedirs(OUT, exist_ok=True)
    exe = P.programme()
    with concurrent.futures.ProcessPoolExecutor() as pool:
        pcm = dict(zip(numeros, pool.map(son_brut, numeros, [exe] * len(numeros))))
    for n, x in pcm.items():
        # même gain pour tous (trois voies à fond : 1,5), sauf les plus doux
        crete = float(np.abs(x).max())
        gain = min(0.89 / crete, max(0.6, 0.45 / crete))
        chemin = os.path.join(OUT, "%02d.mp3" % n)
        ecrire_mp3(chemin, x, gain)
        print("%02d.mp3 : %.1f s, %3d Ko, crête %.2f x %.2f, moyenne %.3f" %
              (n, len(x) / 44100, os.path.getsize(chemin) // 1024, crete, gain, float((x * gain).std())))
    with open(os.path.join(OUT, "notes.js"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(notes_js())


if __name__ == "__main__":
    main(sys.argv[1:])
