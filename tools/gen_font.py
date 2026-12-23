"""gen_font.py : la police 8 x 8 de MIDITEST (src/police.asm).

C'est la police des titres du tutoriel, Press Start 2P, relevée sur sa grille
de 8 x 8 points, plus quelques signes graphiques dessinés ici (cadres,
barres).  Comme le demande sa licence (SIL OFL 1.1), cette version modifiée
ne porte pas le nom réservé et reste sous la même licence : le texte est dans
docs/assets/fonts/OFL-PressStart2P.txt et sur la disquette (POLICE.TXT).

    python tools/gen_font.py        (pip install fonttools brotli pillow)

160 caractères : les codes 32 à 127, puis 128 à 191.  Dans un texte UTF-8, une
lettre accentuée s'écrit #C3 suivi d'un octet de 128 à 191 : prtxt saute le #C3
et le second octet est directement le code du caractère (#A9 = é, #89 = É...).
Les codes 128 à 191 sans lettre française servent aux signes graphiques, ou
restent vides : la disquette espagnole y met á, í, ó, ú et ñ (tools/lang.py).
"""
import io
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WOFF = os.path.join(ROOT, "docs", "assets", "fonts", "PressStart2P-Regular.woff2")
OUT = os.path.join(ROOT, "src", "police.asm")

ACCENTS = "ÀÂÇÈÉÊÎàâçèéêëîïôùû"
SIGNES = {
    0x90: ("cadre, haut gauche", ["", "", "", "...#####", "...#####", "...##", "...##", "...##"]),
    0x91: ("cadre, haut droit", ["", "", "", "#####", "#####", "...##", "...##", "...##"]),
    0x92: ("cadre, bas gauche", ["...##", "...##", "...##", "...#####", "...#####"]),
    0x93: ("cadre, bas droit", ["...##", "...##", "...##", "#####", "#####"]),
    0x94: ("cadre, horizontal", ["", "", "", "########", "########"]),
    0x95: ("cadre, vertical", ["...##"] * 8),
    0x96: ("barre, plein", ["", "######", "######", "######", "######", "######", "######"]),
    0x97: ("barre, vide", ["", "", "", "..##", "..##"]),
    0x98: ("flèche haut", "↑"), 0x99: ("flèche bas", "↓"),
    0x9A: ("flèche gauche", "←"), 0x9B: ("flèche droite", "→"),
    0x9C: ("tirets", ["", "", "", "#####", "#####"]),
}


def grille(lignes):
    """8 chaînes (# = point allumé, complétées à droite) -> 8 octets."""
    lignes = list(lignes) + [""] * (8 - len(lignes))
    return bytes(sum(0x80 >> x for x, c in enumerate(li) if c == "#") for li in lignes)


def lecteur():
    """-> une fonction qui donne les 8 octets d'une lettre de la police du site."""
    from fontTools.ttLib import TTFont
    from PIL import Image, ImageDraw, ImageFont
    f = TTFont(WOFF)
    connus = f.getBestCmap()
    f.flavor = None
    tampon = io.BytesIO()
    f.save(tampon)
    tampon.seek(0)
    police = ImageFont.truetype(tampon, 8)

    def lettre(c):
        assert ord(c) in connus, c
        im = Image.new("1", (8, 8), 0)
        d = ImageDraw.Draw(im)
        d.fontmode = "1"
        d.text((0, 0), c, font=police, fill=1)
        return bytes(sum(0x80 >> x for x in range(8) if im.getpixel((x, y))) for y in range(8))
    return lettre


def relever():
    """{code: (nom, 8 octets)} lu dans la police du site."""
    lettre = lecteur()
    jeu = {n: (chr(n), lettre(chr(n))) for n in range(32, 127)}
    for c in ACCENTS:
        prefixe, code = c.encode("utf-8")
        assert prefixe == 0xC3
        jeu[code] = (c, lettre(c))
    for code, (nom, dessin) in SIGNES.items():
        assert code not in jeu
        jeu[code] = (nom, lettre(dessin) if isinstance(dessin, str) else grille(dessin))
    return jeu


def ecrire(jeu):
    lignes = ["; Fichier généré par tools/gen_font.py - ne pas modifier à la main.",
              "; Police 8 x 8 de MIDITEST, dérivée de Press Start 2P :",
              "; Copyright 2012 The Press Start 2P Project Authors (cody@zone38.net),",
              "; licence SIL Open Font License 1.1 (docs/assets/fonts/OFL-PressStart2P.txt).",
              "police:                         ; codes 32 à 191, 8 octets chacun"]
    for code in range(32, 192):
        nom, octets = jeu.get(code, ("", bytes(8)))
        lignes.append("        db " + ",".join("#%02x" % b for b in octets) +
                      ("     ; #%02x %s" % (code, nom) if nom else ""))
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lignes) + "\n")


if __name__ == "__main__":
    ecrire(relever())
    print("OK : src/police.asm")
