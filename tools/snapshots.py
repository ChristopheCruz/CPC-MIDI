"""snapshots.py : les captures d'écran de MIDITEST, par langue (docs/assets/img/fr/...).

MIDITEST tourne dans le CPC simulé, et le programme du Pro Micro (compilé pour
le PC, tools/promicro_hote.cpp) lui envoie les notes, comme sur le vrai
montage.  L'image est relue dans la mémoire vidéo, avec les modes et les
encres envoyés au Gate Array : bordure comprise, 1344 x 864 points.

    python tools/snapshots.py [fr en es] [menu sonde capture trace reception jouer]
"""
import bisect
import os
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import gen_screen as G  # noqa: E402
import lang  # noqa: E402
import test_miditest as M  # noqa: E402
import test_promicro as P  # noqa: E402

OUT = os.path.join(ROOT, "docs", "assets", "img")
BORD, ZOOM = 32, 2                            # points de l'image
LIGNE, PREMIERE = 64, 72                      # µs par ligne ; lignes entre le
#                                               retour de trame et l'écran


def modes(cpc):
    """Le mode de chacune des 200 lignes, pendant la dernière trame complète."""
    debut = (cpc.t // cpc.TRAME - 1) * cpc.TRAME
    instants = [t for t, _ in cpc.modes]
    for y in range(200):
        i = bisect.bisect_right(instants, debut + (PREMIERE + y) * LIGNE) - 1
        yield cpc.modes[i][1]


def encres(octet, mode):
    """Les encres des 8 demi-points d'un octet, de gauche à droite."""
    def bits(*rangs):
        return sum((octet >> r & 1) << n for n, r in enumerate(rangs))
    if mode == 0:
        return [bits(7, 3, 5, 1)] * 4 + [bits(6, 2, 4, 0)] * 4
    if mode == 1:
        return [e for x in range(4) for e in [bits(7 - x, 3 - x)] * 2]
    return [bits(7 - x) for x in range(8)]


def photo(cpc):
    """L'écran du CPC -> (largeur, hauteur, lignes d'encres) ; un point du mode 2
    fait 2 x 4 points de l'image, l'encre 16 est la bordure."""
    large = 640 * ZOOM + 2 * BORD
    vide = bytes([16]) * large
    lignes = [vide] * BORD
    for y, mode in enumerate(modes(cpc)):
        base = 0xC000 + (y >> 3) * 80 + (y & 7) * 0x800
        points = [e for o in cpc.mem[base:base + 80] for e in encres(o, mode) for _ in range(ZOOM)]
        lignes += [bytes([16]) * BORD + bytes(points) + bytes([16]) * BORD] * (2 * ZOOM)
    return large, len(lignes) + BORD, lignes + [vide] * BORD


def ecrire_png(chemin, cpc):
    w, h, lignes = photo(cpc)
    palette = b"".join(bytes(G.cpc_rgb(M.COULEURS.index(c))) for c in cpc.palette)

    def bloc(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    with open(chemin, "wb") as fh:
        fh.write(b"\x89PNG\r\n\x1a\n" + bloc(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 3, 0, 0, 0)) +
                 bloc(b"PLTE", palette) +
                 bloc(b"IDAT", zlib.compress(b"".join(b"\x00" + li for li in lignes), 9)) +
                 bloc(b"IEND", b""))


def jouer(touche, evenements, duree, son=0):
    """Un test du menu ; les notes passent par le Pro Micro."""
    sortie, _ = P.pro_micro(evenements, duree)
    cpc = M.MidiCPC()
    t0 = cpc.start_test(touche, son)
    cpc.lines[6] = M.Line([(t0 + 1000 + t, o) for t, o in sortie])
    cpc.run_to(t0 + duree)
    return cpc


def scene_menu():
    cpc = M.MidiCPC()
    cpc.to_menu()
    cpc.run_to(cpc.t + 3 * cpc.TRAME)         # (une trame complète avec les deux modes)
    return cpc


def scene_sonde():
    ev = M.stream([0x90, 60, 100, 64, 100, 67, 100] * 60, 1000, gap_us=9000)
    sortie, _ = P.pro_micro(ev, 900_000)
    cpc = M.MidiCPC()
    cpc.to_menu()
    cpc.menu("1", until="TS_LOOP")
    t0 = cpc.t
    cpc.lines[6] = M.Line([(t0 + t, o) for t, o in sortie])
    for _ in range(4):
        cpc.step()
        cpc.run_until("TS_LOOP")
    return cpc


def scene_capture(ev=None):
    ev = ev or M.stream([0x90, 60, 100], 20_000) + M.stream([60, 0], 90_000) + M.stream([64, 90], 150_000)
    sortie, _ = P.pro_micro(ev, 260_000)
    cpc = M.MidiCPC()
    cpc.to_menu()
    cpc.menu("2", until="TC_WAIT")
    t0 = cpc.t
    cpc.lines[6] = M.Line([(t0 + t, o) for t, o in sortie])
    cpc.run_until("TC_KEY", 400_000_000)
    return cpc


def scene_trace():
    """La touche T de CAPTURE : le signal dessiné, ici un accord de huit notes."""
    cpc = scene_capture(M.stream([0x90] + [o for n in (48, 52, 55, 60, 64, 67, 72, 76) for o in (n, 100)], 20_000))
    cpc.taper(M.KEY_T)
    cpc.run_until("TR_KEY", 400_000_000)
    cpc.run_to(cpc.t + 3 * cpc.TRAME)
    return cpc


def scene_reception():
    ev = (M.stream([0x90, 60, 100], 50_000) + M.stream([0xB0, 1, 32], 150_000) +
          M.stream([0x80, 60, 64], 250_000) + M.stream([0xE0, 0, 80], 350_000) +
          M.stream([0xC0, 3], 450_000) + M.stream([0x90, 67, 90, 67, 0], 550_000))
    return jouer("3", M.with_clock(ev, 500, 2_200_000), 2_300_000)


def scene_jouer():
    ev = (M.stream([0x90, 48, 104], 100_000) + M.stream([0x90, 52, 90], 120_000) +
          M.stream([0x90, 55, 90], 140_000) + M.stream([0x90, 72, 96], 160_000) +
          M.stream([0xE0, 0, 90], 300_000))
    return jouer("4", M.with_clock(ev, 500, 1_900_000), 2_000_000, son=8)


SCENES = {"menu": scene_menu, "sonde": scene_sonde, "capture": scene_capture, "trace": scene_trace,
          "reception": scene_reception, "jouer": scene_jouer}

if __name__ == "__main__":
    toutes = ("fr",) + lang.LANGUES
    for langue in [a for a in sys.argv[1:] if a in toutes] or toutes:
        M.choisir(langue)
        os.makedirs(os.path.join(OUT, langue), exist_ok=True)
        for nom in [a for a in sys.argv[1:] if a not in toutes] or SCENES:
            ecrire_png(os.path.join(OUT, langue, nom + ".png"), SCENES[nom]())
            print("OK : docs/assets/img/%s/%s.png" % (langue, nom))
