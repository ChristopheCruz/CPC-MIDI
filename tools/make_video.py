"""make_video.py : la vidéo du site, tournée dans le CPC simulé, dans chaque langue.

L'image de lancement, le menu, puis JOUER pendant que le Pro Micro lui passe
« Dans l'antre du roi de la montagne » (Grieg, 1875) : une note à la fois, un
son par phrase, et des percussions dans les blancs de la mélodie.  C'est le vrai
programme : l'écran est relu dans la mémoire vidéo 50 fois par seconde et le
son refait à partir des valeurs envoyées à la puce (tools/ay_render.py).

    python tools/make_video.py [fr en es]    # docs/assets/video/cpc-midi-fr.mp4...
                                             (environ 2 minutes par langue)

Il faut le paquet z80, numpy, g++ et ffmpeg.
"""
import os
import subprocess
import sys
import tempfile
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import numpy as np  # noqa: E402

import ay_render  # noqa: E402
import gen_screen as G  # noqa: E402
import gen_sounds as S  # noqa: E402
import lang  # noqa: E402
import snapshots  # noqa: E402
import test_miditest as M  # noqa: E402
import test_promicro as P  # noqa: E402

OUT = os.path.join(ROOT, "docs", "assets", "video")
IMAGE_US = 20_000                             # 50 images par seconde
W, H, BORD = 672, 432, 16                     # moitié de tools/snapshots.py

# --- le morceau -----------------------------------------------------------------
A = ("B2:.5 C#3:.5 D3:.5 E3:.5 F#3:.5 D3:.5 F#3:1 | F3:.5 C#3:.5 F3:1 E3:.5 C3:.5 E3:1 | "
     "B2:.5 C#3:.5 D3:.5 E3:.5 F#3:.5 D3:.5 F#3:.5 B3:.5 | A3:.5 F#3:.5 D3:.5 F#3:.5 A3:2")
B = ("F#3:.5 G#3:.5 A#3:.5 B3:.5 C#4:.5 A#3:.5 C#4:1 | D4:.5 A#3:.5 D4:1 C#4:.5 A#3:.5 C#4:1 | "
     "F#3:.5 G#3:.5 A#3:.5 B3:.5 C#4:.5 A#3:.5 C#4:1 | D4:.5 A#3:.5 D4:1 C#4:2")
FIN = "B3:.5 .:.5 B3:.5 .:.5 | F#4:.5 .:.5 B3:.5 .:.5 | .:1 B3:4"
BATTERIE, GROSSE, CAISSE, TOM, CYMBALE = 24, 48, 50, 57, 59
# (son, tempo, notes, octaves en plus, percussions dans les blancs)
PHRASES = [(11, 124, A, 0, False), (7, 134, A, 1, False), (2, 146, B, 0, False),
           (19, 158, A, 1, False), (6, 172, B, 0, True), (1, 188, A, 1, True), (17, 188, FIN, 0, True)]
# les coups pendant une note d'un temps, de deux temps, un silence d'un demi-temps, d'un temps
COUPS = {1.0: [(0.5, CAISSE)], 2.0: [(0.5, GROSSE), (1.0, CAISSE), (1.5, CAISSE)]}
ROULEMENT = [(0.0, TOM), (0.25, TOM), (0.5, CAISSE), (0.75, CAISSE)]


def morceau():
    """-> octets du clavier [(µs, octet)], durée en ms."""
    m, t0 = [], 0.0                           # (ms, octets)

    def frapper(t, coups, ms, son, suite):
        """Une série de coups, puis retour au son de la phrase."""
        m.append((t + coups[0][0] * ms - 6, (0xC0, BATTERIE - 1)))
        for temps, n in coups:
            m.extend([(t + temps * ms, (0x90, n, 118)), (t + temps * ms + 60, (0x80, n, 0))])
        m.append((suite - 8, (0xC0, son - 1)))

    for son, tempo, notes, octave, batterie in PHRASES:
        air, ms = S.Air(tempo, notes, tenue=0.96, fin=0), 60_000.0 / tempo
        m.append((t0 + S.DEBUT - 8, (0xC0, son - 1)))
        fin_air, avant = t0 + air.duree, t0 + S.DEBUT
        for i, (a, b, n, v) in enumerate(air.notes):
            suite = air.notes[i + 1][0] + t0 if i + 1 < len(air.notes) else fin_air
            a, b, duree = a + t0, b + t0, round((b - a) / 0.96 / ms, 2)
            if batterie and a - avant > 0.9 * ms:          # un temps de silence : roulement
                frapper(a - ms, ROULEMENT, ms, son, a)
            elif batterie and a - avant > 0.4 * ms:        # un demi-temps : un coup
                frapper(a - ms / 2, [(0.0, GROSSE)], ms, son, a)
            if batterie and duree in COUPS:
                b = a + 0.46 * ms
                frapper(a, COUPS[duree], ms, son, suite)
            m += [(a, (0x90, n + 12 * octave, v)), (b, (0x80, n + 12 * octave, 0))]
            avant = suite if duree in COUPS else a + duree * ms
        t0 = fin_air - S.DEBUT
    out, libre = [], 0.0
    for t, data in sorted(m, key=lambda x: x[0]):
        t = max(t * 1000, libre)
        out += [(t + 320 * i, o) for i, o in enumerate(data)]
        libre = t + 320 * len(data)
    return out, t0 + S.DEBUT


# --- le film ----------------------------------------------------------------------
LUT = np.array([[snapshots.encres(o, mode) for o in range(256)] for mode in (0, 1, 2)], np.uint8)
BASES = np.array([0xC000 + (y >> 3) * 80 + (y & 7) * 0x800 for y in range(200)])


def couleurs(encres):
    return np.array([G.cpc_rgb(M.COULEURS.index(c)) for c in encres], np.uint8)


def image(cpc):
    """L'écran du CPC, bordure comprise : comme snapshots.photo, en deux fois
    plus petit (un point du mode 2 = 1 x 2)."""
    mem = np.frombuffer(bytes(cpc.mem[0xC000:0x10000]), np.uint8)
    octets = mem[(BASES - 0xC000)[:, None] + np.arange(80)[None, :]]
    modes = np.array(list(snapshots.modes(cpc)))
    points = LUT[modes[:, None], octets].reshape(200, 640)
    out = np.full((H, W), 16, np.uint8)
    out[BORD:-BORD, BORD:-BORD] = np.repeat(points, 2, axis=0)
    return couleurs(cpc.palette)[out].tobytes()


def lancement():
    """L'image de lancement (docs/assets/img/cpc-midi.png), avec la bordure."""
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", os.path.join(snapshots.OUT, "cpc-midi.png"),
                        "-vf", "scale=640:400:flags=neighbor,pad=%d:%d:%d:%d:black" % (W, H, BORD, BORD),
                        "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], check=True, capture_output=True)
    return r.stdout


def tourner():
    """-> images (une par 20 ms), son à 44,1 kHz."""
    ev, duree = morceau()
    duree = int(duree * 1000)
    sortie, _ = P.pro_micro(ev, duree + 500_000)
    cpc = M.MidiCPC()
    cpc.to_menu()
    images = [lancement()] * 150                                  # 3 s
    menu = []

    def filmer(us, ou):
        fin = cpc.t + us
        t = cpc.t
        while t < fin:
            t += IMAGE_US
            cpc.run_to(t)
            ou.append(image(cpc))
    filmer(1_300_000, menu)
    debut = cpc.t
    cpc.taper(M.CHIFFRES["4"])
    jeu = []
    while cpc.m.pc != cpc.addr("RX_IDLE"):
        cpc.step()
        if cpc.t >= debut + IMAGE_US * (len(jeu) + 1):
            jeu.append(image(cpc))
    t0 = debut + IMAGE_US * (len(jeu) + 25)
    cpc.lines[6] = M.Line([(t0 + t, o) for t, o in sortie])
    while cpc.t < t0 + duree + 1_600_000:
        cpc.run_to(debut + IMAGE_US * (len(jeu) + 1))
        jeu.append(image(cpc))
    print("erreurs %d, octets sautés %d" % (cpc.var("RX_ERRS", 2), cpc.var("RX_SKIPS", 2)))
    pcm = ay_render.render(cpc.ay_writes, IMAGE_US * len(jeu), debut)
    images += menu + jeu
    silence = np.zeros((len(images) - len(jeu)) * ay_render.RATE // 50, np.float32)
    return images, np.concatenate([silence, pcm])


def main(langue):
    M.choisir(langue)
    os.makedirs(OUT, exist_ok=True)
    images, pcm = tourner()
    pcm = pcm * (0.89 / float(np.abs(pcm).max()))
    with tempfile.TemporaryDirectory() as d:
        son = os.path.join(d, "son.wav")
        with wave.open(son, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(ay_render.RATE)
            w.writeframes((pcm * 32767).astype("<i2").tobytes())
        mp4 = os.path.join(OUT, "cpc-midi-%s.mp4" % langue)
        ff = subprocess.Popen(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H),
             "-r", "50", "-i", "-", "-i", son, "-vf", "scale=%d:%d:flags=neighbor" % (W * 2, H * 2),
             "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-preset", "slow", "-tune", "animation",
             "-c:a", "aac", "-b:a", "128k", "-map_metadata", "-1", "-shortest", "-movflags", "+faststart", mp4],
            stdin=subprocess.PIPE)
        for im in images:
            ff.stdin.write(im)
        ff.stdin.close()
        if ff.wait():
            raise SystemExit("ffmpeg a échoué")
    print("OK : docs/assets/video/cpc-midi-%s.mp4, %.1f s, %d Ko" % (langue, len(images) / 50, os.path.getsize(mp4) // 1024))


if __name__ == "__main__":
    for une in sys.argv[1:] or ("fr",) + lang.LANGUES:
        main(une)
