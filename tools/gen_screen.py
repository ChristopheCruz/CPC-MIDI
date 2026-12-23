"""gen_screen.py : l'écran de chargement de CPC-MIDI et le bandeau du menu.

Repris de SEQ-16 (tools/gen_screen.py) : même mode, mêmes encres, même
compression.  Le soleil est une prise MIDI, la grille un clavier de piano où
do, mi et sol sont allumés (l'essai que joue le Pro Micro).

Mode 0 du CPC : 160 x 200 pixels (deux fois plus larges que hauts), 16
couleurs parmi les 27 de la palette.

    build/MIDITEST.SCR             la mémoire écran (#C000-#FFFF, 16 Ko),
                                   compressée (lz_pack)
    src/loader_inks.asm            les 16 encres et la bordure (src/loader.asm)
    docs/assets/img/cpc-midi.png   l'aperçu (x8 en largeur, x4 en hauteur)
    build/BANDEAU.LZ               le haut du menu de MIDITEST : la même scène
                                   sur 84 lignes, compressée ligne par ligne
    src/bandeau.asm                sa hauteur et ses 16 encres (src/miditest.asm)

    python tools/gen_screen.py         écrit tout cela (avant d'assembler)
    python tools/gen_screen.py --disk  et met le chargeur (build/loader.bin) et
                                       l'écran sur build/miditest-fr.dsk

Sur la disquette : MIDITEST (le chargeur, sans extension : RUN"MIDITEST le
trouve avant MIDITEST.BIN), MIDITEST.SCR (l'écran), MIDITEST.BIN (le programme),
POLICE.TXT (la licence de la police, voir tools/gen_font.py).
"""
import math
import os
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

W, H = 160, 200
LV = (0, 128, 255)
LOADER_ADDR = 0xA400                       # voir src/loader.asm
LOGO, SUBTITLE = "CPC-MIDI", "MIDITEST V1.2"
# Les 16 encres (couleurs du firmware, 0 à 26) et la bordure
INKS = [0, 1, 4, 10, 8, 16, 15, 24, 26, 20, 2, 7, 3, 6, 23, 25]
#       0 noir 1 bleu nuit 2 violet 3 mauve 4 magenta 5 rose 6 orange
#       7 jaune 8 blanc 9 cyan 10 bleu 11 rose pâle 12 rouge sombre 13 rouge
#       14 bleu pastel 15 jaune pâle
BORDER = 0
# Le menu : les encres 0 à 3 sont celles du texte en mode 1, sous le bandeau ;
# 13, 14 et 15 sont do, mi et sol, que le menu allume et éteint.
ENCRES_MENU = [1, 24, 20, 26, 0, 4, 10, 8, 16, 15, 2, 6, 23, 20, 24, 16]
HAUT_BANDEAU = 84
DO, MI, SOL = 16, 17, 18                   # encres provisoires de scene()


def cpc_rgb(n):
    """Couleur n du firmware -> RGB (vert = n / 9, rouge = n / 3 mod 3, bleu = n mod 3)."""
    return (LV[(n // 3) % 3], LV[n // 9], LV[n % 3])


# --- polices --------------------------------------------------------------------
F3 = {                                     # 3 x 5 : le texte
    " ": ["...", "...", "...", "...", "..."],
    "A": [".#.", "#.#", "###", "#.#", "#.#"], "C": [".##", "#..", "#..", "#..", ".##"],
    "D": ["##.", "#.#", "#.#", "#.#", "##."], "E": ["###", "#..", "##.", "#..", "###"],
    "H": ["#.#", "#.#", "###", "#.#", "#.#"], "I": ["###", ".#.", ".#.", ".#.", "###"],
    "M": ["#.#", "###", "###", "#.#", "#.#"], "N": ["##.", "#.#", "#.#", "#.#", "#.#"],
    "O": [".#.", "#.#", "#.#", "#.#", ".#."], "P": ["##.", "#.#", "##.", "#..", "#.."],
    "Q": [".#.", "#.#", "#.#", "##.", ".##"], "R": ["##.", "#.#", "##.", "#.#", "#.#"],
    "S": [".##", "#..", ".#.", "..#", "##."], "T": ["###", ".#.", ".#.", ".#.", ".#."],
    "U": ["#.#", "#.#", "#.#", "#.#", "###"], "1": [".#.", "##.", ".#.", ".#.", "###"],
    "2": ["##.", "..#", ".#.", "#..", "###"], "6": [".##", "#..", "###", "#.#", "###"],
    "8": ["###", "#.#", "###", "#.#", "###"], "V": ["#.#", "#.#", "#.#", "#.#", ".#."],
    ".": ["...", "...", "...", "...", ".#."],
}
F7 = {                                     # 7 x 9 : le logo
    "C": [".#####.", "##...##", "##.....", "##.....", "##.....", "##.....", "##.....", "##...##", ".#####."],
    "P": ["######.", "##...##", "##...##", "##...##", "######.", "##.....", "##.....", "##.....", "##....."],
    "-": [".......", ".......", ".......", ".......", ".#####.", ".......", ".......", ".......", "......."],
    "M": ["##...##", "###.###", "#######", "##.#.##", "##.#.##", "##...##", "##...##", "##...##", "##...##"],
    "I": [".######", "...##..", "...##..", "...##..", "...##..", "...##..", "...##..", "...##..", ".######"],
    "D": ["#####..", "##..##.", "##...##", "##...##", "##...##", "##...##", "##...##", "##..##.", "#####.."],
}


class Img:
    def __init__(self, bg=0):
        self.p = [[bg] * W for _ in range(H)]

    def px(self, x, y, c):
        if 0 <= x < W and 0 <= y < H:
            self.p[y][x] = c

    def rect(self, x, y, w, h, c):
        for j in range(y, y + h):
            for i in range(x, x + w):
                self.px(i, j, c)

    def text(self, s, x, y, c, shadow=None):
        for ch in s:
            g = F3[ch]
            for j, row in enumerate(g):
                for i, b in enumerate(row):
                    if b == "#":
                        if shadow is not None:
                            self.px(x + i + 1, y + j + 1, shadow)
                        self.px(x + i, y + j, c)
            x += len(g[0]) + 1

    def centered(self, s, y, c, shadow=None):
        w = sum(len(F3[ch][0]) + 1 for ch in s) - 1
        self.text(s, (W - w) // 2, y, c, shadow)

    def logo(self, y, grad, sx=2, sy=3, shadow=None):
        w = sum((len(F7[c][0]) + 1) * sx for c in LOGO) - sx
        for layer in ("shadow", "face"):
            if layer == "shadow" and shadow is None:
                continue
            x = (W - w) // 2
            for ch in LOGO:
                g = F7[ch]
                for j, row in enumerate(g):
                    c = grad[min(j * len(grad) // len(g), len(grad) - 1)]
                    for i, b in enumerate(row):
                        if b != "#":
                            continue
                        for dj in range(sy):
                            for di in range(sx):
                                if layer == "shadow":
                                    self.px(x + i * sx + di + 2, y + j * sy + dj + 2, shadow)
                                else:
                                    self.px(x + i * sx + di, y + j * sy + dj, c)
                x += (len(g[0]) + 1) * sx


def scene(img, sky, horizon, front, soleil, broches, reliefs, etoiles, pente, touches):
    """Ciel en bandes, soleil en prise MIDI, montagnes, clavier de piano en
    perspective de la ligne horizon à la ligne front.
      sky      : les bandes du ciel, de haut en bas
      soleil   : (centre, rayon) ; broches : écart au centre, en x et en y
      reliefs  : hauteurs des deux plans de montagnes, en fonction de x
      pente    : largeur d'une touche à la ligne d (depuis l'horizon)
      touches  : encres de do, mi et sol"""
    for j in range(horizon):
        band = j * len(sky) // horizon
        c = sky[band]
        if j % 8 == 7 and band < len(sky) - 1:     # tramage entre deux bandes
            c = sky[band + 1]
        img.rect(0, j, W, 1, c)
    for (sx, sy) in etoiles:
        img.px(sx, sy, 8)
    cx, (cy, r) = 80, soleil                       # le soleil...
    sun = [7, 7, 15, 6, 6, 5, 13, 4]
    for y in range(cy - r, cy + 1):
        dy = cy - y
        half = int(math.sqrt(max(0, r * r - dy * dy))) // 2
        band = (y - (cy - r)) * len(sun) // (r + 1)
        img.rect(cx - half, y, 2 * half, 1, sun[min(band, len(sun) - 1)])
    for angle in (162, 126, 90, 54, 18):           # ... en prise MIDI : 5 broches
        t = math.radians(angle)
        px, py = cx + broches[0] * math.cos(t), cy - 3 - broches[1] * math.sin(t)
        if r > 30:
            img.rect(round(px) - 1, round(py) - 2, 3, 5, 2)
            img.rect(round(px), round(py) - 1, 1, 3, 0)
        else:
            img.rect(round(px), round(py) - 1, 1, 3, 0)
    for x in range(W):                             # montagnes (deux plans)
        h1, h2 = reliefs(x)
        img.rect(x, horizon - h1, 1, h1, 2)
        img.rect(x, horizon - h2, 1, h2, 1)
    lit = dict(zip((-2, 0, 2), touches))           # do, mi, sol allumés
    loin = (front - horizon) * 9 // 60
    for y in range(horizon, front):                # touches blanches
        step = pente(y - horizon)
        for x in range(W):
            u = (x + 0.5 - 80) / step + 0.5
            k = math.floor(u)
            c = lit.get(k, 8)
            if c == 8 and y < horizon + loin:      # au loin : bleu pastel
                c = 14
            if (u - k) * step < 1 and (step > 9.25 or abs(k) < 4):
                c = 2 if step < 15.25 else 4       # séparation entre deux touches
            img.px(x, y, c)
    noires = (front - horizon) * 31 // 60
    for y in range(horizon, horizon + noires):     # touches noires
        step = pente(y - horizon)
        for k in range(-24, 25):
            if (k + 2) % 7 in (0, 3):              # rien entre si-do et mi-fa
                continue
            x0, x1 = 80 + (k - 0.5 - 0.3) * step, 80 + (k - 0.5 + 0.3) * step
            img.rect(round(x0), y, max(1, round(x1) - round(x0)), 1,
                     0 if y < horizon + noires - 3 else 1)
    img.rect(0, horizon, W, 1, 5)                  # horizon
    img.rect(0, front, W, 1, 5)                    # devant du clavier


def draw():
    """L'écran de chargement."""
    img = Img(0)
    front = 180
    scene(img, [1, 1, 1, 2, 2, 3, 3, 4], 120, front, (96, 36), (12, 24),
          lambda x: (18 + int(9 * math.sin(x * 0.09) + 6 * math.sin(x * 0.23 + 1)),
                     10 + int(5 * math.sin(x * 0.15 + 2))),
          [(9, 8), (27, 30), (52, 12), (118, 9), (144, 25), (133, 44), (16, 52),
           (74, 4), (101, 36), (150, 6)],
          lambda d: 4 + 30 * d / 80, (9, 7, 5))
    img.rect(0, front + 1, W, H - front - 1, 0)
    img.logo(14, [8, 9, 9, 9, 14, 10, 10, 10, 2], shadow=0)
    img.centered(SUBTITLE, 46, 5)
    img.centered("AMSTRAD CPC 6128", 187, 8)
    return img.p


def bandeau():
    """Le haut du menu : la même scène sur 84 lignes, avec les encres du menu."""
    img = Img(1)
    def reliefs(x):                                # plus bas devant le soleil
        creux = 1 - 0.62 * math.exp(-((x - 80) / 20) ** 2)
        return (round((11 + 4 * math.sin(x * 0.09 + 0.6) + 3 * math.sin(x * 0.23 + 1)) * creux),
                round((6 + 2.5 * math.sin(x * 0.15 + 2)) * creux))
    scene(img, [1, 1, 1, 1, 2, 3, 3, 4], 56, HAUT_BANDEAU - 1, (54, 24), (8, 14), reliefs,
          [(5, 6), (150, 5), (11, 25), (148, 23), (31, 38), (126, 40), (2, 16), (156, 14)],
          lambda d: 4 + 30 * d / 38, (DO, MI, SOL))
    img.logo(2, [8, 9, 9, 9, 14, 10, 10, 10, 10], shadow=0)
    encre = {c: n for n, c in reversed(list(enumerate(ENCRES_MENU[:13])))}
    encre[25] = encre[24]                          # jaune pâle : jaune
    vers = {n: encre[c] for n, c in enumerate(INKS) if c in encre}
    vers.update({DO: 13, MI: 14, SOL: 15})
    return [[vers[c] for c in li] for li in img.p[:HAUT_BANDEAU]]


# --- la mémoire écran du mode 0 ------------------------------------------------------
def pack_pair(p0, p1):
    """Deux pixels du mode 0 -> l'octet de la mémoire écran.
    bit 7 = p0 bit 0, 6 = p1 bit 0, 5 = p0 bit 2, 4 = p1 bit 2,
    bit 3 = p0 bit 1, 2 = p1 bit 1, 1 = p0 bit 3, 0 = p1 bit 3."""
    b = 0
    for bit, (src, sh) in enumerate([(p1, 3), (p0, 3), (p1, 1), (p0, 1),
                                     (p1, 2), (p0, 2), (p1, 0), (p0, 0)]):
        b |= ((src >> sh) & 1) << bit
    return b


def unpack_pair(b):
    p0 = ((b >> 7) & 1) | ((b >> 3) & 1) << 1 | ((b >> 5) & 1) << 2 | ((b >> 1) & 1) << 3
    p1 = ((b >> 6) & 1) | ((b >> 2) & 1) << 1 | ((b >> 4) & 1) << 2 | (b & 1) << 3
    return p0, p1


def screen_address(y, xbyte):
    """Décalage dans #C000-#FFFF de l'octet xbyte (0-79) de la ligne y."""
    return (y & 7) * 0x800 + (y >> 3) * 80 + xbyte


def to_scr(img):
    scr = bytearray(0x4000)
    for y in range(H):
        for xb in range(80):
            scr[screen_address(y, xb)] = pack_pair(img[y][2 * xb], img[y][2 * xb + 1])
    return bytes(scr)


def from_scr(scr):
    img = [[0] * W for _ in range(H)]
    for y in range(H):
        for xb in range(80):
            img[y][2 * xb], img[y][2 * xb + 1] = unpack_pair(scr[screen_address(y, xb)])
    return img


# --- compression (décodée par src/loader.asm, ld_unlz) ------------------------------
# Une suite de jetons, jusqu'à 16 384 octets écrits :
#   c = 0 à 127    : c + 1 octets bruts suivent
#   c = 128 à 255  : copie de c - 125 octets (3 à 130), pris d (2 octets, poids
#                    faible d'abord) octets en arrière dans ce qui est déjà écrit
LZ_MIN, LZ_MAX, LZ_WINDOW = 3, 130, 4096


def lz_pack(data):
    out = bytearray()
    lit = bytearray()
    heads = {}                                     # 3 octets -> positions

    def flush():
        nonlocal lit
        while lit:
            out.append(min(len(lit), 128) - 1)
            out.extend(lit[:128])
            lit = lit[128:]

    def add(pos):
        if pos + 3 <= len(data):
            heads.setdefault(data[pos:pos + 3], []).append(pos)
    i = 0
    while i < len(data):
        best, dist = 0, 0
        for j in reversed(heads.get(data[i:i + 3], [])[-64:]):
            if i - j > LZ_WINDOW:
                break
            n = 0
            while i + n < len(data) and n < LZ_MAX and data[j + n] == data[i + n]:
                n += 1
            if n > best:
                best, dist = n, i - j
        if best >= LZ_MIN:
            flush()
            out.append(128 + best - LZ_MIN)
            out += dist.to_bytes(2, "little")
            for k in range(best):
                add(i + k)
            i += best
        else:
            lit.append(data[i])
            add(i)
            i += 1
    flush()
    return bytes(out)


def lz_unpack(packed, size=0x4000):
    out = bytearray()
    i = 0
    while len(out) < size:
        c = packed[i]
        i += 1
        if c < 128:
            out += packed[i:i + c + 1]
            i += c + 1
        else:
            d = packed[i] | packed[i + 1] << 8
            i += 2
            for _ in range(c - 128 + LZ_MIN):
                out.append(out[-d])
    return bytes(out)


# --- fichiers ------------------------------------------------------------------------
def write_png(path, img, sx=8, sy=4):
    rows = []
    for y in range(H):
        line = b"".join(bytes(cpc_rgb(INKS[c])) * sx for c in img[y])
        rows += [b"\x00" + line] * sy

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    data = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", W * sx, H * sy, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(data)


def bandeau_lignes(img):
    """Le bandeau, ligne par ligne (80 octets chacune), prêt à compresser."""
    return b"".join(bytes(pack_pair(li[2 * x], li[2 * x + 1]) for x in range(80)) for li in img)


def bandeau_asm(taille):
    return "\n".join([
        "; Fichier généré par tools/gen_screen.py - ne pas modifier à la main.",
        "; Le bandeau du menu (build/BANDEAU.LZ, %d octets) et les encres du menu" % taille,
        "; (couleurs du firmware) ; 13, 14 et 15 : do, mi et sol.",
        "BANDEAU_H equ %d" % HAUT_BANDEAU,
        "encres_menu:",
        "        db " + ",".join("%2d" % n for n in ENCRES_MENU), ""])


def inks_asm():
    return "\n".join([
        "; Fichier généré par tools/gen_screen.py - ne pas modifier à la main.",
        "; Les 16 encres de l'écran de chargement (couleurs du firmware), puis la bordure.",
        "loader_inks:",
        "        db " + ",".join("%2d" % n for n in INKS),
        "        db %d" % BORDER, ""])


def write_all():
    assert len(INKS) == 16 and all(0 <= n <= 26 for n in INKS)
    img = draw()
    scr = to_scr(img)
    assert from_scr(scr) == img
    packed = lz_pack(scr)
    assert lz_unpack(packed) == scr
    with open(os.path.join(ROOT, "build", "MIDITEST.SCR"), "wb") as fh:
        fh.write(packed)
    write_png(os.path.join(ROOT, "docs", "assets", "img", "cpc-midi.png"), img)
    with open(os.path.join(ROOT, "src", "loader_inks.asm"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(inks_asm())
    lignes = bandeau_lignes(bandeau())
    lz = lz_pack(lignes)
    assert lz_unpack(lz, len(lignes)) == lignes
    with open(os.path.join(ROOT, "build", "BANDEAU.LZ"), "wb") as fh:
        fh.write(lz)
    with open(os.path.join(ROOT, "src", "bandeau.asm"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(bandeau_asm(len(lz)))
    return packed


def add_to_disk(packed, dsk):
    """Le chargeur (MIDITEST) et l'écran (MIDITEST.SCR) sur la disquette."""
    import amsdsk
    with open(os.path.join(ROOT, "build", "loader.bin"), "rb") as fh:
        loader = fh.read()
    amsdsk.add_file(dsk, "MIDITEST", loader, load=LOADER_ADDR, exec_addr=LOADER_ADDR)
    amsdsk.add_file(dsk, "MIDITEST.SCR", packed, load=0xC000)
    with open(os.path.join(ROOT, "docs", "assets", "fonts", "OFL-PressStart2P.txt"),
              encoding="ascii") as fh:
        amsdsk.add_text(dsk, "POLICE.TXT", fh.read())     # la licence de la police
    print("OK : build/%s, avec le chargeur, MIDITEST.SCR et POLICE.TXT" % os.path.basename(dsk))


if __name__ == "__main__":
    packed = write_all()
    print("OK : build/MIDITEST.SCR (%d octets), src/loader_inks.asm, docs/assets/img/cpc-midi.png,"
          " build/BANDEAU.LZ, src/bandeau.asm" % len(packed))
    if "--disk" in sys.argv:
        add_to_disk(packed, os.path.join(ROOT, "build", "miditest-fr.dsk"))
