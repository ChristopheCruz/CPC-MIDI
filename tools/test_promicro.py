"""Tests du programme du Pro Micro (promicro/promicro.ino), sans carte.

Le croquis est compilé tel quel pour le PC avec une horloge simulée
(tools/promicro_hote.cpp).  On vérifie :
- ce qui passe et ce qui est jeté, le statut implicite, les molettes ;
- le rythme d'envoi vers BUSY (pause, réveil) ;
- la chaîne complète : clavier -> Pro Micro -> MIDITEST sur le CPC simulé
  (tools/test_miditest.py), en jeu très rapide avec time code et horloge, en
  rejouant pendant que le CPC dessine son écran, et avec chacun des 24 sons,
  molette en mouvement : rien ne se perd, et le CPC a toujours fini de traiter
  un message quand le suivant arrive.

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


def octets_reprise(touche, retard):
    a = [0x90, 60, 100, 60, 0] * (4 if touche == "3" else 1)
    return M.stream(a, 50_000) + M.stream([62, 100, 64, 100, 62, 0, 64, 0], 50_000 + retard)


def dernier_appel(exe, touche):
    """Le dernier appel du récepteur avant l'affichage (139e de silence).
    -> les retards de reprise() pour lesquels le réveil du Pro Micro commence
    au début et à la fin de cet appel."""
    tard = 1_500_000
    sortie, _ = pro_micro(octets_reprise(touche, tard), 50_000 + tard + 100_000, exe=exe)
    avance = min(t for t, _ in sortie if t > tard) - tard
    cpc = M.MidiCPC()
    origine = cpc.start_test(touche) + 1000
    cpc.lines[6] = M.Line([(origine + t, o) for t, o in sortie])
    appel, quiet, mem = cpc.addr("RX_CALL"), cpc.addr("QUIET"), cpc.mem
    while cpc.m.pc != appel or mem[quiet] != 138:
        cpc.step()
    debut, retour = cpc.t, mem[cpc.m.sp] | mem[cpc.m.sp + 1] << 8
    while cpc.m.pc != retour:
        cpc.step()
    return debut - origine - avance, cpc.t - origine - avance


def reprise(exe, touche, retard):
    """Une note, 1 s de silence (le CPC dessine), puis une reprise."""
    ev = octets_reprise(touche, retard)
    attendu = [(0x90, 60, 100), (0x90, 60, 0)] * (4 if touche == "3" else 1) + \
        [(0x90, 62, 100), (0x90, 64, 100), (0x90, 62, 0), (0x90, 64, 0)]
    return attendu, chaine(exe, touche, ev, 50_000 + retard + 40_000)


def programmes(exe, seed):
    """Du jeu serré, et souvent un autre son : la note qui suit un changement
    de programme arrive 1 à 12 ms plus tard."""
    rnd = random.Random(seed)
    m, t = [], 60_000 + 731 * seed
    for _ in range(12):
        m.append((t, (0xC0, rnd.randrange(24))))
        u = t + rnd.randint(900, 12_000)
        for _ in range(rnd.randint(3, 9)):
            n = rnd.randint(40, 90)
            m.append((u, (0x90, n, rnd.randint(8, 127))))
            m.append((u + rnd.randint(4_000, 60_000), (0x80, n, 0)))
            u += rnd.randint(3_000, 40_000)
        t = u + rnd.randint(5_000, 120_000)
    m.sort()
    ev, libre = [], 0
    for te, data in m:
        te = max(te, libre)
        ev += M.stream(data, te)
        libre = te + 320 * len(data)
    vus, errs, sautes = chaine(exe, "4", ev, libre + 50_000)
    return [d for _, d in m], ([v[:2] if v[0] == 0xC0 else v for v in vus], errs, sautes)


class BoutEnBout(unittest.TestCase):
    """Avec MIDITEST tel qu'il est sur la disquette : rien ne se perd.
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

    def test_reprise_au_pire_moment(self):
        """Le réveil du Pro Micro commence pendant le dernier appel avant
        l'affichage : il est sauté en entier, mais une note arrive."""
        for touche in "43":
            debut, fin = dernier_appel(programme(), touche)
            self.assertLess(fin - debut, 1000)
            self.tous(reprise, [(touche, debut + (fin - debut) * k // 8) for k in range(-1, 11)])

    def test_changements_de_son(self):
        """La v1.1 perdait une note sur trente environ après un changement de
        programme."""
        self.tous(programmes, [(seed,) for seed in range(100, 108)])


def tous_les_gestes(son, seed):
    """Un son, du jeu serré, la molette en rafales. -> octets, fin, notes."""
    rnd = random.Random(seed * 100 + son)
    m, t = [(30_000, (0xC0, son))], 250_000
    for _ in range(18):
        n = rnd.randint(24, 100)
        m.append((t, (0x90, n, rnd.randint(8, 127))))
        m.append((t + rnd.randint(12_000, 160_000), (0x80, n, 0)))
        t += rnd.choice((8_000, 15_000, 40_000, 90_000, 150_000))
    x = 250_000
    while x < t:
        for _ in range(rnd.randint(5, 40)):
            m.append((x, (0xE0, rnd.randint(0, 127), rnd.randint(0, 127))))
            x += 5_000
        x += rnd.randint(20_000, 200_000)
    m.sort()
    ev, libre = [], 0
    for te, data in m:
        te = max(te, libre)
        ev += M.stream(data, te)
        libre = te + 320 * len(data)
    return ev, t + 600_000, [d for _, d in m if d[0] != 0xE0]


def durees(exe, son, seed):
    """-> notes jouées, attendues, le plus long traitement d'un message, d'un
    silence (µs), erreurs."""
    ev, fin, attendu = tous_les_gestes(son, seed)
    sortie, _ = pro_micro(ev, fin, exe=exe)
    cpc = M.MidiCPC()
    t0 = cpc.start_test("4")
    cpc.lines[6] = M.Line([(t0 + 1000 + t, o) for t, o in sortie])
    appel, jouer, lu = cpc.addr("RX_CALL"), cpc.addr("PLAY_MSG"), cpc.addr("RX_READ")
    rs, d1, d2, quiet = (cpc.addr(n) for n in ("MP_RS", "MP_D1", "MP_D2", "QUIET"))
    mem, vus, pire, debut = cpc.mem, [], [0, 0], None
    while cpc.t < t0 + fin:
        pc = cpc.m.pc
        if pc == appel and debut is None:
            sp = cpc.m.sp
            # (après 1 s de silence, les compteurs s'affichent en surveillant la ligne)
            debut = (mem[sp] | mem[sp + 1] << 8, cpc.t, mem[lu] == cpc.m.e, mem[quiet] == 139)
        elif debut and pc == debut[0]:
            if not debut[3]:
                pire[debut[2]] = max(pire[debut[2]], cpc.t - debut[1])
            debut = None
        elif pc == jouer and mem[rs] != 0xE0:
            vus.append((mem[rs], mem[d1], mem[d2])[:2 if mem[rs] == 0xC0 else 3])
        cpc.step()
    return vus, attendu, pire[0], pire[1], cpc.var("RX_ERRS", 2)


class TousLesSons(unittest.TestCase):
    """Le Pro Micro laisse 2 ms après chaque message ; le CPC en attend 0,45
    avant de traiter.  Un message doit donc prendre moins de 1,5 ms ; un
    silence (pas du son, clavier, affichage), qui peut couper un réveil, moins
    de 1 ms."""

    def test_durees(self):
        exe = programme()
        with concurrent.futures.ProcessPoolExecutor(12) as pool:
            essais = [(son, pool.submit(durees, exe, son, 1 + son % 3)) for son in range(24)]
            for son, r in essais:
                vus, attendu, message, silence, erreurs = r.result()
                with self.subTest(son=M.SONS[son][0]):
                    self.assertEqual((vus, erreurs), (attendu, 0))
                    self.assertLess(message, 1500)
                    self.assertLess(silence, 1000)


if __name__ == "__main__":
    unittest.main(verbosity=2)
