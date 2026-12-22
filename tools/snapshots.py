"""snapshots.py : les captures d'écran de MIDITEST (docs/assets/img/).

MIDITEST tourne dans le CPC simulé, et le programme du Pro Micro (compilé pour
le PC, tools/promicro_hote.cpp) lui envoie les notes, comme sur le vrai
montage.  L'écran est dessiné avec la police de la ROM du CPC (mode 2 :
80 colonnes, encre cyan sur fond noir), bordure comprise, en 1344 x 864.

La police vient de la ROM système du CPC 6128 (OS6128.ROM).  Elle n'est pas
dans le dépôt : le script la cherche dans la variable CPC_ROM, puis dans le
WinAPE de CPC-DISK voisin (cpc_tools/WinAPE20B2/ROM/OS6128.ROM).

    python tools/snapshots.py [--rom C:\\WinAPE\\ROM\\OS6128.ROM]
"""
import argparse
import os
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import test_miditest as M  # noqa: E402
import test_promicro as P  # noqa: E402

OUT = os.path.join(ROOT, "docs", "assets", "img")
FOND, ENCRE = bytes((0, 0, 0)), bytes((0, 255, 255))
BORD, ZOOM, MATRICE = 32, 2, 0x3800        # points ; matrice des caractères dans la ROM


def trouver_rom(explicite=None):
    essais = [explicite, os.environ.get("CPC_ROM")]
    d = ROOT
    for _ in range(6):
        d = os.path.dirname(d)
        essais += [os.path.join(d, n, "cpc_tools", "WinAPE20B2", "ROM", "OS6128.ROM")
                   for n in ("CPC-DISK", "AmstradCPC")]
    for c in essais:
        if c and os.path.isfile(c):
            return c
    raise SystemExit("OS6128.ROM introuvable : --rom <fichier> ou variable CPC_ROM")


def dessiner(ecran, police):
    """80 x 25 caractères -> (largeur, hauteur, RGB) ; un point du mode 2 fait
    2 x 4 points de l'image."""
    large = 640 * ZOOM + 2 * BORD
    vide = FOND * large
    lignes = [vide] * BORD
    for rang in ecran:
        for y in range(8):
            ligne = bytearray(FOND * BORD)
            for c in rang:
                bits = police[ord(c) * 8 + y]
                for x in range(8):
                    ligne += (ENCRE if bits & (0x80 >> x) else FOND) * ZOOM
            ligne += FOND * BORD
            lignes += [bytes(ligne)] * (2 * ZOOM)
    lignes += [vide] * BORD
    return large, len(lignes), b"".join(lignes)


def ecrire_png(chemin, w, h, rgb):
    raw = b"".join(b"\x00" + rgb[y * w * 3:(y + 1) * w * 3] for y in range(h))

    def bloc(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    with open(chemin, "wb") as fh:
        fh.write(b"\x89PNG\r\n\x1a\n" + bloc(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                 + bloc(b"IDAT", zlib.compress(raw, 9)) + bloc(b"IEND", b""))


def copie(cpc):
    return [list(r) for r in cpc.screen]


def jouer(touche, evenements, duree):
    """Un test du menu ; les notes passent par le Pro Micro. -> dernier écran."""
    sortie, _ = P.pro_micro(evenements, duree)
    cpc = M.MidiCPC()
    t0 = cpc.start_test(touche)
    cpc.lines[6] = M.Line([(t0 + 1000 + t, o) for t, o in sortie])
    cpc.space_at = t0 + duree
    vus = []
    cpc.on_key_read = lambda c: vus.append(copie(c)) if c.t < c.space_at else None
    cpc.run_until("MENU_KEY", 2_000_000_000)
    return vus[-1]


def scene_menu():
    cpc = M.MidiCPC()
    cpc.to_menu()
    return copie(cpc)


def scene_sonde():
    ev = M.stream([0x90, 60, 100, 64, 100, 67, 100] * 60, 1000, gap_us=9000)
    sortie, _ = P.pro_micro(ev, 900_000)
    cpc = M.MidiCPC()
    cpc.to_menu()
    t0 = cpc.t
    cpc.lines[6] = M.Line([(t0 + t, o) for t, o in sortie])
    cpc.space_at, cpc.space_len = t0 + 900_000, 500_000
    vus = []
    cpc.on_key_read = lambda c: vus.append(copie(c)) if c.t < c.space_at else None
    cpc.menu("1")
    return vus[-1]


def scene_capture():
    ev = M.stream([0x90, 60, 100], 20_000) + M.stream([60, 0], 90_000) + M.stream([64, 90], 150_000)
    sortie, _ = P.pro_micro(ev, 260_000)
    cpc = M.MidiCPC()
    cpc.to_menu()
    cpc.chars = [ord("2")]
    cpc.step()
    cpc.run_until("TC_WAIT")
    t0 = cpc.t
    cpc.lines[6] = M.Line([(t0 + t, o) for t, o in sortie])
    cpc.run_until("TC_KEY", 400_000_000)
    return copie(cpc)


def scene_reception():
    ev = (M.stream([0x90, 60, 100], 50_000) + M.stream([0xB0, 1, 32], 150_000) +
          M.stream([0x80, 60, 64], 250_000) + M.stream([0xE0, 0, 80], 350_000) +
          M.stream([0xC0, 3], 450_000) + M.stream([0x90, 67, 90, 67, 0], 550_000))
    return jouer("3", M.with_clock(ev, 500, 3_500_000), 3_600_000)


def scene_jouer():
    ev = M.stream([0xC0, 3], 30_000) + M.stream([0x90, 43, 104], 300_000)
    return jouer("4", M.with_clock(ev, 500, 2_600_000), 2_700_000)


SCENES = {"menu": scene_menu, "sonde": scene_sonde, "capture": scene_capture,
          "reception": scene_reception, "jouer": scene_jouer}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom")
    with open(trouver_rom(ap.parse_args().rom), "rb") as fh:
        police = fh.read()[MATRICE:MATRICE + 2048]
    os.makedirs(OUT, exist_ok=True)
    for nom, scene in SCENES.items():
        ecrire_png(os.path.join(OUT, nom + ".png"), *dessiner(scene(), police))
        print("OK : docs/assets/img/%s.png" % nom)
