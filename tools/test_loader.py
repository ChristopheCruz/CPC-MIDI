"""Tests de l'écran de chargement (tools/gen_screen.py, src/loader.asm).

RUN"MIDITEST lance le chargeur MIDITEST (sans extension) : il affiche
MIDITEST.SCR en mode 0, charge MIDITEST.BIN, laisse l'image quelques secondes
(ou jusqu'à une touche) et lance le programme comme RUN".

    python tools/test_loader.py            (après build.sh ; pip install z80)
"""
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import amsdsk  # noqa: E402
import gen_screen  # noqa: E402
import test_miditest as M  # noqa: E402

DSK = M.DSK                                   # (MIDITEST_LANGUE : voir test_miditest.py)


def read(*parts):
    with open(os.path.join(ROOT, *parts), "rb") as fh:
        return fh.read()


class Fichiers(unittest.TestCase):
    def test_ecran(self):
        packed = read("build", "MIDITEST.SCR")
        self.assertLess(len(packed), 4096)                       # compressé, avant #5000
        scr = gen_screen.lz_unpack(packed)
        self.assertEqual(len(scr), 0x4000)
        self.assertEqual(gen_screen.from_scr(scr), gen_screen.draw())

    def test_a_jour(self):
        self.assertEqual(read("src", "loader_inks.asm").decode("utf-8"), gen_screen.inks_asm())

    def test_disquette(self):
        files = amsdsk.list_files(DSK)
        for name in ("MIDITEST", "MIDITEST.SCR", "MIDITEST.BIN", "POLICE.TXT"):
            self.assertIn(name, files)
        self.assertEqual(amsdsk.read_file(DSK, "MIDITEST.SCR"), read("build", "MIDITEST.SCR"))
        self.assertEqual(amsdsk.read_file(DSK, "MIDITEST"), read("build", "loader.bin"))
        for name, load in (("MIDITEST", 0xA400), ("MIDITEST.BIN", 0x0400)):
            head = amsdsk.read_file(DSK, name, keep_header=True)[:128]
            self.assertEqual(head[0x12], 2, name)                # binaire
            self.assertEqual(head[0x15] | head[0x16] << 8, load, name)
            self.assertEqual(head[0x1A] | head[0x1B] << 8, load, name)
        # la licence de la police accompagne le programme (SIL OFL 1.1)
        texte = amsdsk.read_file(DSK, "POLICE.TXT").rstrip(b"\x1a").replace(b"\r\n", b"\n")
        self.assertEqual(texte, read("docs", "assets", "fonts", "OFL-PressStart2P.txt").replace(b"\r\n", b"\n"))


class Demarrage(unittest.TestCase):
    def lancer(self, ecran=True, touche=None):
        """Le chargeur sur une copie de la disquette, jusqu'au menu de MIDITEST.
        touche : appuyée tant de µs après l'apparition de l'image
        -> machine, ce qu'on voyait au moment de lancer le programme"""
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        dsk = os.path.join(d, "t.dsk")
        shutil.copy(DSK, dsk)
        if not ecran:
            amsdsk.remove_file(dsk, "MIDITEST.SCR")
        cpc = M.MidiCPC()
        cpc.firmware = True                                      # jusqu'au programme
        cpc.poke(0x0400, bytes(0x3C00))                          # rien en mémoire
        cpc.use_disk(dsk)
        cpc.chars = [13, 13]                                     # frappées avant l'image
        vu, modes = {}, []
        orig, bord, lire, mode = (cpc.handlers[n] for n in (
            "MC_START_PROGRAM", "SCR_SET_BORDER", "KM_READ_CHAR", "SCR_SET_MODE"))

        def start():
            vu.update(ecran=cpc.peek(0xC000, 0x4000), encres=dict(cpc.inks), mode=modes[-1],
                      duree=cpc.t - vu.get("image", cpc.t))
            orig()
            cpc.firmware = False
            cpc.m.iff1 = cpc.m.iff2 = 0                          # (le programme commence par DI)

        def bordure():                                           # la dernière couleur posée
            vu["image"] = cpc.t
            bord()

        def clavier():
            if touche is not None and cpc.t > vu["image"] + touche and not vu.get("frappe"):
                vu["frappe"] = True
                cpc.chars.append(32)
            lire()

        def changer_mode():
            modes.append(cpc.m.a)
            mode()
        cpc.handlers = dict(cpc.handlers, MC_START_PROGRAM=start, SCR_SET_BORDER=bordure,
                            KM_READ_CHAR=clavier, SCR_SET_MODE=changer_mode)
        cpc.poke(0xA400, read("build", "loader.bin"))
        cpc.m.iff1 = cpc.m.iff2 = 1
        cpc.m.sp, cpc.m.pc = 0xC000, 0xA400
        cpc.run_until("MENU_KEY", 400_000_000)
        return cpc, vu

    def test_image_puis_programme(self):
        cpc, vu = self.lancer()
        self.assertEqual(vu["mode"], 0)
        self.assertEqual(vu["ecran"], gen_screen.lz_unpack(read("build", "MIDITEST.SCR")))
        self.assertEqual(vu["encres"], dict(enumerate(gen_screen.INKS)))
        self.assertEqual(cpc.started, [(0x0400, 0xFF)])          # lancé comme RUN"
        self.assertIn(M.VERSION, cpc.row(13))
        self.assertEqual(cpc.file_errors, [])
        self.assertTrue(3_990_000 <= vu["duree"] < 5_000_000, vu["duree"])   # le temps de la voir

    def test_une_touche_suffit(self):
        cpc, vu = self.lancer(touche=1_500_000)
        self.assertTrue(1_500_000 <= vu["duree"] < 1_600_000, vu["duree"])
        self.assertIn(M.VERSION, cpc.row(13))

    def test_sans_image(self):
        cpc, _ = self.lancer(ecran=False)
        self.assertEqual(cpc.started, [(0x0400, 0xFF)])
        self.assertIn(M.VERSION, cpc.row(13))


if __name__ == "__main__":
    unittest.main(verbosity=2)
