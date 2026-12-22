"""Tests du programme du Pro Micro (promicro/promicro.ino), sans carte.

Le croquis est compilé tel quel pour le PC avec une horloge simulée
(tools/promicro_hote.cpp).  On vérifie :
- ce qui passe et ce qui est jeté, le statut implicite, les molettes ;
- le rythme d'envoi vers BUSY (pause, réveil) ;
- la chaîne complète : clavier -> Pro Micro -> MIDITEST v1.1 sur le CPC
  simulé (tools/test_miditest.py), en jeu très rapide avec time code et
  horloge, et en rejouant pendant que le CPC dessine son écran.

    python tools/test_promicro.py          (g++ ; pip install z80)
"""
import atexit
import concurrent.futures
import os
import random
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_miditest as M  # noqa: E402

PAUSE, FENETRE, VEILLE, DESSIN, OCTET = 2000, 6000, 900_000, 5000, 320
_exe = None


def programme():
    """Compile le croquis pour le PC (une fois par processus parent)."""
    global _exe
    if _exe is None:
        d = tempfile.mkdtemp()
        atexit.register(shutil.rmtree, d, True)
        _exe = os.path.join(d, "promicro")
        subprocess.run(["g++", "-std=c++17", "-O1", "-Wall", "-Wextra", "-Werror", "-o", _exe,
                        os.path.join(HERE, "promicro_hote.cpp")], check=True)
    return _exe


def pro_micro(events, fin, touches=(), moniteur=False, seul=False, exe=None):
    """Octets du clavier [(µs, octet)] -> octets vers BUSY, texte du moniteur."""
    lignes = [] if seul else ["R 0 254"]        # FE : le clavier est là
    lignes += ["R %.1f %d" % e for e in sorted(events)]
    lignes += ["U %.1f %s" % t for t in touches] + ["F %.1f" % fin]
    r = subprocess.run([exe or programme()] + (["-m"] if moniteur else []), check=True,
                       input="\n".join(lignes), capture_output=True, text=True)
    return [(float(t), int(o)) for t, o in (x.split() for x in r.stdout.splitlines())], r.stderr


def decouper(sortie):
    """-> messages [(µs, octets)], réveils [(µs, nombre d'octets 80)].
    Chaque message porte son statut ; un 80 sans données est un réveil."""
    msgs, reveils = [], []
    for t, o in sortie:
        if o >= 0x80:
            msgs.append((t, [o]))
        else:
            msgs[-1][1].append(o)
    out = []
    for t, m in msgs:
        if len(m) > 1:
            out.append((t, tuple(m)))
        elif reveils and t - reveils[-1][2] < OCTET + 1:
            reveils[-1][1:] = [reveils[-1][1] + 1, t]
        else:
            assert m == [0x80], m
            reveils.append([t, 1, t])
    return out, [(t, n) for t, n, _ in reveils]


class Filtre(unittest.TestCase):
    def passe(self, data, gap_us=0.0, **kw):
        ev = M.stream(data, 100_000, gap_us=gap_us)
        sortie, texte = pro_micro(ev, ev[-1][0] + 1_000_000, **kw)
        self.assertNotIn("DEBORDEMENT", texte)
        return [m for _, m in decouper(sortie)[0]]

    def test_tous_les_messages_de_canal(self):
        self.assertEqual(
            self.passe([0x90, 60, 100, 0x80, 60, 64, 0xB3, 64, 127, 0xC0, 5, 0xE1, 0, 80, 0xD0, 33,
                        0xA2, 61, 20]),
            [(0x90, 60, 100), (0x80, 60, 64), (0xB3, 64, 127), (0xC0, 5), (0xE1, 0, 80), (0xD0, 33),
             (0xA2, 61, 20)])

    def test_statut_implicite(self):
        """Le CPC reçoit toujours le statut, même si le clavier l'économise."""
        self.assertEqual(self.passe([0x90, 60, 100, 64, 100, 60, 0]),
                         [(0x90, 60, 100), (0x90, 64, 100), (0x90, 60, 0)])

    def test_horloge_time_code_sysex_jetes(self):
        self.assertEqual(self.passe([0xF8, 0xF1, 0x23, 0xFE, 0xF2, 1, 2, 0xF3, 4, 0xF6, 0xFA, 0xFC,
                                     0xF0, 0x7F, 0x7F, 1, 1, 0xF8, 5, 6, 7, 8, 0xF7]), [])

    def test_time_code_entre_deux_notes(self):
        """Que le clavier renvoie ou non son statut après le time code."""
        self.assertEqual(self.passe([0x90, 60, 100, 0xF1, 0x23, 62, 90, 0xF1, 0x34, 0x90, 64, 80]),
                         [(0x90, 60, 100), (0x90, 62, 90), (0x90, 64, 80)])

    def test_horloge_au_milieu_d_un_message(self):
        self.assertEqual(self.passe([0x90, 0xF8, 60, 0xF8, 100, 62, 0xFE, 90]),
                         [(0x90, 60, 100), (0x90, 62, 90)])

    def test_branche_au_milieu_d_un_message(self):
        self.assertEqual(self.passe([60, 100, 0x90, 62, 90]), [(0x90, 62, 90)])

    def test_moniteur(self):
        ev = M.stream([0x90, 60, 100, 60, 0, 0xF8, 0xF1, 1, 0xE0, 0, 64], 100_000)
        _, texte = pro_micro(ev, 600_000, touches=[(500_000, "c")], moniteur=True)
        self.assertEqual(texte.splitlines(),
                         ["90 3C 64  NOTE ON  C 4 vel 100 canal 1", "90 3C 00  NOTE OFF C 4 vel 0 canal 1",
                          "E0 00 40  canal 1",
                          "recus 3, envoyes 3, regroupes 0, perdus 0, jetes : horloge 1, time code 1"])


class Rythme(unittest.TestCase):
    def verifier(self, sortie):
        """Pause après chaque envoi ; réveil si la ligne s'est tue trop longtemps."""
        msgs, reveils = decouper(sortie)
        paquets = sorted([(t, OCTET * len(m), 0) for t, m in msgs] +
                         [(t, OCTET * n, n) for t, n in reveils])
        fin, pause = 0.0, 0
        for t, duree, n in paquets:
            silence = t - fin
            self.assertGreaterEqual(silence, pause - 8)
            if n == 0:
                self.assertLessEqual(silence, FENETRE + 60, "message sans réveil")
            else:
                self.assertGreater(silence, FENETRE)
                self.assertEqual(n, 12 if silence > VEILLE + 60 else 1 if silence < VEILLE else n)
            fin, pause = t + duree, DESSIN if n == 12 else PAUSE
        return msgs, reveils

    def test_jeu_aleatoire(self):
        for seed in range(6):
            ev, attendu, fin = M.keyboard(seed, 2, gap_ms=(25, 60, 120)[seed % 3], mtc=True)
            sortie, texte = pro_micro([(100_000 + t, o) for t, o in ev], fin + 1_000_000)
            msgs, _ = self.verifier(sortie)
            self.assertEqual([m for _, m in msgs], attendu)
            self.assertNotIn("DEBORDEMENT", texte)

    def test_reveil_long_apres_un_silence(self):
        ev = M.stream([0x90, 60, 100], 100_000) + M.stream([60, 0], 1_500_000) + \
            M.stream([62, 100], 1_600_000)
        _, reveils = self.verifier(pro_micro(ev, 2_000_000)[0])
        self.assertEqual([n for _, n in reveils], [1, 12, 1])

    def test_accord_de_dix_notes(self):
        """10 notes collées : la dernière part 30 ms après la première."""
        ev = M.stream([0x90] + [x for n in range(10) for x in (48 + n, 100)], 100_000)
        msgs, _ = self.verifier(pro_micro(ev, 300_000)[0])
        self.assertEqual([m[1] for _, m in msgs], list(range(48, 58)))
        self.assertLess(msgs[-1][0] - msgs[0][0], 30_000)

    def test_retard_d_une_note_seule(self):
        ev = M.stream([0x90, 60, 100], 100_000)
        (t, _), = self.verifier(pro_micro(ev, 300_000)[0])[0]
        self.assertLess(t - (100_000 + 3 * OCTET), 2_800)
        ev = M.stream([0x90, 60, 100], 1_500_000)       # après un long silence
        (t, _), = self.verifier(pro_micro(ev, 1_700_000)[0])[0]
        self.assertLess(t - (1_500_000 + 3 * OCTET), 9_200)

    def test_molette_a_fond_pendant_le_jeu(self):
        """Molette au débit maximal du MIDI : les notes passent sans attendre,
        et la dernière position de la molette arrive."""
        ev, t, notes, v = [], 100_000.0, [], 0
        rnd = random.Random(1)
        for i in range(1500):
            v = rnd.randrange(128)
            data = [0xE0, v, v]
            if i % 40 == 20:
                n = 48 + i % 24
                notes.append((t, (0x90, n, 100)))
                data = [0x90, n, 100] + data
            ev += M.stream(data, t)
            t += len(data) * OCTET
        sortie, texte = pro_micro(ev, t + 500_000)
        msgs, _ = self.verifier(sortie)
        recues = [(t, m) for t, m in msgs if m[0] == 0x90]
        self.assertEqual([m for _, m in recues], [m for _, m in notes])
        self.assertLess(max(a[0] - b[0] for a, b in zip(recues, notes)), 8_000)
        self.assertEqual(msgs[-1][1], (0xE0, v, v))
        self.assertNotIn("DEBORDEMENT", texte)


class Tutoriel(unittest.TestCase):
    def test_programme_affiche(self):
        """Le tutoriel montre exactement le programme (build.sh le recopie)."""
        racine = os.path.dirname(HERE)
        with open(os.path.join(racine, "promicro", "promicro.ino"), encoding="utf-8") as a, \
                open(os.path.join(racine, "docs", "promicro.txt"), encoding="utf-8") as b:
            self.assertEqual(a.read(), b.read())


class Essai(unittest.TestCase):
    """Do mi sol sans clavier, pour vérifier le côté CPC."""
    AIR = [(s, n, 100) for n in (60, 64, 67) for s in (0x90, 0x80)]

    def test_se_repete_sans_clavier(self):
        msgs, _ = decouper(pro_micro([], 8_500_000, seul=True)[0])
        self.assertEqual([m for _, m in msgs], self.AIR * 2)

    def test_s_arrete_au_premier_octet(self):
        msgs, _ = decouper(pro_micro([(1_100_000, 0xF8)], 9_000_000, seul=True)[0])
        self.assertEqual([m for _, m in msgs], self.AIR[:2])     # note en cours relâchée

    def test_commande_t(self):
        msgs, _ = decouper(pro_micro([], 6_000_000, touches=[(3_000_000, "t")])[0])
        self.assertEqual([m for _, m in msgs], self.AIR)


def chaine(exe, touche, events, fin):
    """Clavier -> Pro Micro -> MIDITEST sur le CPC simulé.
    -> messages vus par MIDITEST, erreurs, sautes."""
    sortie, _ = pro_micro(events, fin + 300_000, exe=exe)
    cpc = M.MidiCPC()
    t0 = cpc.start_test(touche)
    cpc.lines[6] = M.Line([(t0 + 1000 + t, o) for t, o in sortie])
    cpc.space_at = t0 + fin + 400_000
    vus, h = [], cpc.addr("PLAY_MSG" if touche == "4" else "LOG_MSG")
    rs, d1, d2 = cpc.addr("MP_RS"), cpc.addr("MP_D1"), cpc.addr("MP_D2")
    step = cpc.step

    def spy():
        if cpc.m.pc == h:
            vus.append((cpc.mem[rs], cpc.mem[d1], cpc.mem[d2]))
        step()
    cpc.step = spy
    cpc.run_until("MENU_KEY", 2_000_000_000)
    return vus, cpc.var("RX_ERRS", 2), cpc.var("RX_SKIPS", 2)


def jeu(exe, touche, seed, gap, clock, mtc):
    ev, attendu, fin = M.keyboard(seed, 1.5, gap_ms=gap, clock=clock, mtc=mtc)
    return attendu, chaine(exe, touche, [(50_000 + 370 * seed + t, o) for t, o in ev], fin + 60_000)


def reprise(exe, touche, retard):
    """Une note, 1 s de silence (le CPC dessine), puis une reprise."""
    a = [0x90, 60, 100, 60, 0] * (4 if touche == "3" else 1)
    ev = M.stream(a, 50_000) + M.stream([62, 100, 64, 100, 62, 0, 64, 0], 50_000 + retard)
    attendu = [(0x90, 60, 100), (0x90, 60, 0)] * (4 if touche == "3" else 1) + \
        [(0x90, 62, 100), (0x90, 64, 100), (0x90, 62, 0), (0x90, 64, 0)]
    return attendu, chaine(exe, touche, ev, 50_000 + retard + 40_000)


class BoutEnBout(unittest.TestCase):
    """Avec MIDITEST v1.1, tel qu'il est sur la disquette : rien ne se perd.
    (Son compteur Sautes peut monter : un octet de réveil est tombé pendant
    que le CPC lisait son clavier, c'est son rôle.)"""

    def tous(self, f, cas):
        exe = programme()
        with concurrent.futures.ProcessPoolExecutor() as pool:
            for c, r in [(c, pool.submit(f, exe, *c)) for c in cas]:
                attendu, (vus, errs, _) = r.result()
                with self.subTest(cas=c):
                    self.assertEqual(vus, attendu)
                    self.assertEqual(errs, 0)

    def test_jeu_tres_rapide(self):
        self.tous(jeu, [("4", s, gap, clock, mtc) for s in range(1, 4)
                        for gap, clock, mtc in ((25, True, True), (60, False, True), (60, True, False))])

    def test_reprise_pendant_l_affichage(self):
        """MIDITEST dessine 1 s après la dernière note : on rejoue juste avant,
        pendant et après."""
        self.tous(reprise, [("4", ms * 1000) for ms in (990, 1012, 1018, 1024, 1030, 1050)] +
                  [("3", ms * 1000) for ms in (1015, 1040, 1070, 1100, 1150, 1200, 1230)])


if __name__ == "__main__":
    unittest.main(verbosity=2)
