"""Tests des trois langues de MIDITEST (tools/lang.py).

- le programme est le même : mêmes adresses, mêmes octets, textes à part ;
- les disquettes contiennent les mêmes fichiers ;
- chaque écran, ouvert dans le CPC simulé, montre tous ses textes en entier et à
  leur place, et rien n'est resté en français.

    python tools/test_lang.py              (après build.sh ; pip install z80)
"""
import functools
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import amsdsk  # noqa: E402
import cpcsim  # noqa: E402
import lang  # noqa: E402
import test_miditest as M  # noqa: E402

LANGUES = ("fr",) + lang.LANGUES
DEBUT = 0x0400                                # l'adresse du programme
GLYPHES = {"F_HAUT", "F_BAS", "F_GAUCHE", "F_DROITE", "B_PLEIN", "B_VIDE", "C_H", "TIRET"}


def programme(langue):
    return amsdsk.read_file(lang.dsk(langue), "MIDITEST.BIN")


def symboles(langue):
    return cpcsim.read_symbols(lang.symboles(langue))


def places(langue):
    """Où s'écrit chaque texte : {étiquette: [(ligne, colonne, texte)]}."""
    out = {}
    for fichier, _, _ in lang.ZONES:
        etiquette, ligne, col = "", 0, 1
        with open(os.path.join(lang.SRC if langue == "fr" else lang.dossier(langue), fichier), encoding="utf-8") as fh:
            for li in fh:
                code, _ = lang.couper(li)
                m = re.match(r"(\w+):", code)
                if m:
                    etiquette, ligne, col = m.group(1), 0, 1
                m = re.search(r"\b(db|defs)\s+(.*)", code)
                if not m or not re.match("nom|txt_", etiquette):
                    continue
                jetons = iter(re.findall(r'"[^"]*"|[^,\s]+', m.group(2)))
                if m.group(1) == "defs":
                    col += int(next(jetons))
                    continue
                for j in jetons:
                    if j == "AT":
                        col, ligne = int(next(jetons)), int(next(jetons))
                    elif j == "HAUT":
                        next(jetons)
                    elif j in GLYPHES:
                        col += 1
                    elif j[0] == '"':
                        out.setdefault(etiquette, []).append((ligne, col, j[1:-1]))
                        col += len(j) - 2
    return out


def par_langue(essai):
    """L'essai, une fois par disquette."""
    @functools.wraps(essai)
    def tous(self):
        for langue in LANGUES:
            with self.subTest(langue=langue):
                M.choisir(langue)
                self.langue, self.places = langue, places(langue)
                essai(self)
    return tous


class Traductions(unittest.TestCase):
    def test_rien_ne_manque(self):
        self.assertEqual(lang.problemes(), [])

    def test_les_deux_entrees_ont_la_meme_largeur(self):
        """Au menu, E écrit l'une sur l'autre."""
        for langue in LANGUES:
            self.assertEqual(*(len(lang.texte(t, langue)) for t in ("CASSETTE, prise TAPE 4", "BUSY, imprimante 11   ")))

    def test_lettres(self):
        """Les lettres espagnoles ont le dessin de la police du site."""
        try:
            import gen_font
            lettre = gen_font.lecteur()
        except ImportError:
            self.skipTest("il faut fonttools, brotli et pillow")
        for langue, lettres in lang.LETTRES.items():
            for c, dessin in lettres.items():
                self.assertEqual(lettre(c).hex(), dessin, (langue, c))
        self.assertEqual(lettre("Ó"), lettre("ó"))


class MemeProgramme(unittest.TestCase):
    """Une traduction ne change rien au programme essayé sur le vrai CPC."""

    def test_adresses(self):
        fr = symboles("fr")
        for langue in lang.LANGUES:
            autre = symboles(langue)
            self.assertEqual(set(fr), set(autre))
            bouge = {s for s in fr if fr[s] != autre[s]}
            self.assertEqual({s for s in bouge if not re.match("NOM[0-9]+$|TXT_", s)}, set(), langue)

    def test_octets(self):
        """Hors des textes et des cases vides de la police, seules changent les
        adresses des textes."""
        fr, s = programme("fr"), symboles("fr")
        self.assertEqual(len(fr), s["END_OF_PROGRAM"] - DEBUT)
        zones = [(s["NOM1"], s["POLICE_INIT"]), (s["TXT_ENTETE"], s["CADRE"]), (s["TXT_MENU"], s["NOTE_NAMES"])]
        for langue in lang.LANGUES:
            autre, t = programme(langue), symboles(langue)
            self.assertEqual(len(autre), len(fr), langue)
            textes = {(s[e], t[e]) for e in s if re.match("NOM[0-9]+$|TXT_", e)}
            lettres = {s["POLICE"] + (c.encode("utf-8")[1] - 32) * 8 + i for c in lang.LETTRES.get(langue, {}) for i in range(8)}
            for i in range(len(fr)):
                a = DEBUT + i
                if fr[i] == autre[i] or a in lettres or any(d <= a < f for d, f in zones):
                    continue
                mots = [tuple(b[k] | b[k + 1] << 8 for b in (fr, autre)) for k in (i - 1, i)]
                self.assertTrue(textes & set(mots), "%s : l'octet #%04X a changé" % (langue, a))
            # et le récepteur et le décodeur n'ont pas un octet de différence
            for d, f in (("RX_RUN", "RX_COUNTERS"), ("MP_RESET", "MP_RT"), ("CAPTURE", "ANALYSE_ALL")):
                self.assertLess(s[d], s[f])
                self.assertEqual(fr[s[d] - DEBUT:s[f] - DEBUT], autre[s[d] - DEBUT:s[f] - DEBUT], (langue, d))

    def test_disquettes(self):
        fichiers = amsdsk.list_files(lang.dsk("fr"))
        for langue in lang.LANGUES:
            self.assertEqual(amsdsk.list_files(lang.dsk(langue)), fichiers, langue)
            for nom in ("MIDITEST", "MIDITEST.SCR", "POLICE.TXT"):
                self.assertEqual(amsdsk.read_file(lang.dsk(langue), nom), amsdsk.read_file(lang.dsk("fr"), nom), (langue, nom))
            self.assertEqual(*(amsdsk.read_file(lang.dsk(x), "MIDITEST.BIN", keep_header=True)[:128] for x in (langue, "fr")))


class Ecrans(unittest.TestCase):
    """Chaque écran, dans chaque langue (le français sert de témoin)."""

    def tearDown(self):
        M.choisir(os.environ.get("MIDITEST_LANGUE", "fr"))

    def lire(self, cpc, ligne, col, n):
        return "".join(cpc.case(ligne, col + i)[0] for i in range(n) if col + i <= 40)

    def visible(self, cpc, *etiquettes):
        """Tous les textes de ces étiquettes sont à leur place, en entier."""
        for e in etiquettes:
            for ligne, col, texte in self.places[e]:
                self.assertEqual(self.lire(cpc, ligne, col, len(texte)), texte, (self.langue, e, ligne, col))

    def en_tete(self, cpc, etiquette):
        self.visible(cpc, "txt_entete")
        titre = "".join(t for _, _, t in self.places[etiquette])
        self.assertLessEqual(2 * len(titre), 40)
        self.assertEqual("".join(cpc.grand(3, 1 + 2 * i)[0] if c != " " else " " for i, c in enumerate(titre)), titre)

    def rien_en_francais(self, texte):
        if self.langue == "fr":
            return
        i = lang.LANGUES.index(self.langue)
        permis = "|".join([t[i] for t in lang.TEXTES.values()] + list(lang.COMMUNS))
        for f in lang.TEXTES:
            if len(f.strip()) > 3 and f.strip() not in permis:
                self.assertNotIn(f.strip(), texte, self.langue)

    @par_langue
    def test_menu(self):
        cpc = M.MidiCPC()
        cpc.to_menu()
        self.visible(cpc, "txt_menu")
        for touche, entree in ((None, "txt_busy"), (M.KEY_E, "txt_cas")):
            if touche:
                cpc.taper(touche)
                cpc.step()
                cpc.run_until("MENU_KEY")
            texte = self.places[entree][0][2]
            self.assertEqual(self.lire(cpc, 23, 16, 25), texte.ljust(25))
            self.rien_en_francais("\n".join(cpc.row(n) for n in range(12, 26)))

    @par_langue
    def test_sonde(self):
        cpc = M.MidiCPC()
        cpc.to_menu()
        cpc.menu("1", until="TS_LOOP")
        cpc.lines[6] = M.Line(M.stream([0x90, 0x3C, 0x64] * 120, cpc.t + 1000, gap_us=2000))
        for _ in range(3):
            cpc.step()
            cpc.run_until("TS_LOOP")
        self.en_tete(cpc, "txt_t_sonde")
        self.visible(cpc, "txt_sonde")
        self.rien_en_francais(cpc.screen_text())

    @par_langue
    def test_capture(self):
        cpc = M.MidiCPC()
        cpc.to_menu()
        cpc.menu("2", until="TC_WAIT")
        self.en_tete(cpc, "txt_t_capture")
        self.visible(cpc, "txt_capw")
        ligne, col, texte = self.places["txt_capw"][-1]
        self.assertEqual(self.lire(cpc, ligne, col + len(texte), 5), "BUSY ")       # l'entrée, à la suite
        self.rien_en_francais(cpc.screen_text())
        cpc.lines[6] = M.Line(M.stream([0x90, 0x3C, 0x64], cpc.t + 1000) + M.stream([0x80, 0x3C, 0x40], cpc.t + 9000))
        cpc.run_until("ANALYSE_ALL", 400_000_000)
        self.visible(cpc, "txt_anal")
        cpc.run_until("TC_KEY", 400_000_000)
        self.en_tete(cpc, "txt_t_capture")
        self.visible(cpc, "txt_res")
        self.assertEqual(self.lire(cpc, 14, 10, 6), " BUSY ")
        self.assertEqual(self.lire(cpc, 13, 23, 18), "%s   %s " % (M.T("   RIEN"), M.T("     OK")))
        self.rien_en_francais(cpc.screen_text())
        cpc.taper(M.KEY_T)
        cpc.run_until("TR_KEY", 400_000_000)
        for ligne, col, texte in self.places["txt_trace"]:
            self.assertEqual(cpc.row80(ligne)[col - 1:col - 1 + len(texte)], texte, self.langue)
        self.assertIn("t =", cpc.row80(3))
        self.rien_en_francais(cpc.row80(1) + cpc.row80(24))

    @par_langue
    def test_verdicts(self):
        """(fronts, octets, erreurs) -> verdict, sur 7 colonnes."""
        cpc = M.MidiCPC()
        cpc.call("POLICE_INIT")
        for fronts, octets, erreurs, attendu in ((0, 0, 0, "   RIEN"), (9, 0, 0, "  BRUIT"), (9, 1, 3, "DEFORME"), (9, 1, 0, "     OK")):
            for st in ("ST_CAS", "ST_BUSY"):
                cpc.poke(cpc.addr(st), bytes([1, fronts, 0, 4, 0, 4, 0, octets, erreurs, 0]).ljust(16, b"\0") + b"\xFE")
            cpc.call("SHOW_RESULTS")
            self.visible(cpc, "txt_res")
            for col in (23, 33):
                self.assertEqual(self.lire(cpc, 13, col, 7), M.T(attendu), self.langue)
        cpc.poke(cpc.addr("ST_BUSY") + 7, bytes(1))
        cpc.call("SHOW_RESULTS")
        self.assertEqual(cpc.row(15).strip(), M.T("aucun octet décodé"))

    @par_langue
    def test_reception(self):
        """Les sept messages possibles, leur nom et le canal colonne 32."""
        messages = (((0x90, 60, 100), "NOTE ON  C 4  VEL 100"), ((0x80, 60, 0), "NOTE OFF C 4"),
                    ((0xB1, 7, 32), M.T, "CONTROLE ", "  7 =  32"), ((0xC2, 4), M.T, "PROGRAMME ", "  5"),
                    ((0xE3, 0, 64), "PITCH BEND  8192"), ((0xA4, 60, 9), "AFTERTOUCH C 4   9"),
                    ((0xDF, 80), M.T, "PRESSION ", " 80"))
        cpc = M.MidiCPC()
        t0 = cpc.start_test("3")
        cpc.lines[6] = M.Line(M.reveille([e for i, m in enumerate(messages) for e in M.stream(m[0], t0 + 4000 + 60_000 * i)]))
        cpc.run_to(t0 + 2_600_000)                      # affichage après 1 s de silence
        self.assertEqual(cpc.var("RX_ERRS", 2), 0)
        self.en_tete(cpc, "txt_t_recv")
        self.visible(cpc, "txt_recv", "txt_compteurs")
        for i, m in enumerate(messages):
            texte = m[1] if len(m) == 2 else m[1](m[2]) + m[3]
            self.assertEqual(self.lire(cpc, 6 + i, 10, 22), texte.ljust(22), self.langue)
            self.assertEqual(self.lire(cpc, 6 + i, 32, 8), "%s%2d" % (M.T("CANAL "), (m[0][0] & 15) + 1), self.langue)
        self.assertEqual(self.lire(cpc, 25, 28, 13), (M.T("BUSY repos ") + "1").ljust(13))
        self.rien_en_francais(cpc.screen_text())

    @par_langue
    def test_jouer(self):
        """Les 24 noms à leur place, et les 24 descriptions."""
        cpc = M.MidiCPC()
        cpc.start_test("4")
        self.en_tete(cpc, "txt_t_play")
        self.visible(cpc, "txt_play", "txt_compteurs")
        for n in range(24):
            numero, nom, description = (t for _, _, t in self.places["nom%d" % (n + 1)])
            self.assertEqual(self.lire(cpc, 6 + n % 8, 1 + 13 * (n // 8), 12), (numero + nom).ljust(12), self.langue)
            cpc.poke(cpc.addr("INST_SHOWN"), bytes([n]))
            cpc.call("DESCR_LANCE")
            cpc.call("TX_TOUT")
            self.assertEqual(self.lire(cpc, 15, 1, 40), description.ljust(40), self.langue)
            self.rien_en_francais(cpc.screen_text())


if __name__ == "__main__":
    unittest.main(verbosity=2)
