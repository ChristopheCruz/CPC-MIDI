"""Tests de MIDITEST sur le CPC simulé (tools/cpcsim.py, durées CPC en NOP).

Un signal MIDI (sortie RX du module : 1 au repos, start = 0, 8 bits poids
faible en premier, stop = 1) est présenté sur le bit 7 (cassette) ou le
bit 6 (BUSY) du port B du PPI, au microseconde près.  On vérifie :
- la réception en direct (phases, vitesse +-3 %, fronts montants en retard
  comme avec un 6N138, polarité inversée, octets collés) ;
- la capture et son analyse (octets, erreurs, impulsions, verdict) ;
- les tests complets depuis le menu (SONDE, RECEPTION, JOUER, trace) ;
- les interruptions, que le firmware réactive à chaque affichage ;
- les 8 sons de JOUER, les flèches et RETURN (affichage demandé).

    python tools/test_miditest.py          (après build.sh ; pip install z80)
"""
import bisect
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, HERE)
import amsdsk  # noqa: E402
import cpcsim  # noqa: E402

DSK = os.path.join(ROOT, "build", "miditest.dsk")
SYM = os.path.join(ROOT, "build", "miditest.sym")
cpcsim.FW[0xBC05] = "SCR_SET_OFFSET"
cpcsim.FW[0xBB78] = "TXT_GET_CURSOR"
KEY_ENTER = 6                                 # ENTER du pavé (ligne 0, bit 6)


class Line:
    """Sortie RX du module.  events = [(début en µs, octet), ...]."""

    def __init__(self, events=(), bit_us=32.0, rise_delay=0.0, invert=False):
        self.invert = invert
        times, levels = [], []
        for t0, byte in sorted(events):
            bits = [0] + [(byte >> i) & 1 for i in range(8)] + [1]
            for k, b in enumerate(bits):
                t = t0 + k * bit_us + (rise_delay if b else 0.0)
                if levels and levels[-1] == b:
                    continue
                times.append(t)
                levels.append(b)
        self.times, self.levels = times, levels

    def level(self, t):
        i = bisect.bisect_right(self.times, t) - 1
        lv = 1 if i < 0 else self.levels[i]
        return lv ^ 1 if self.invert else lv


def stream(data, t0, bit_us=32.0, gap_us=0.0):
    """Octets à la suite (gap_us de repos entre deux)."""
    return [(t0 + i * (10 * bit_us + gap_us), b) for i, b in enumerate(data)]


class MidiCPC(cpcsim.CPC):
    def __init__(self):
        binary = amsdsk.read_file(DSK, "MIDITEST.BIN")
        super().__init__(binary, cpcsim.read_symbols(SYM), load=0x1000)
        self.lines = {7: None, 6: None}
        self.space_at = None
        self.space_len = 150_000
        self.key_events = []                  # (début, fin, touche) en µs
        self._blank80()
        a = self.addr
        self.strict = [(a("RX_RUN"), a("RX_COUNTERS")), (a("CAPTURE"), a("ANALYSE_ALL"))]
        # zones où les interruptions doivent toujours être coupées : le
        # récepteur (après son DI d'entrée), l'attente de repos qui suit un
        # affichage et la lecture du clavier
        self.no_irq = [(a("RX_RUN") + 1, a("RX_COUNTERS")), (a("SETTLE"), a("RX_SETUP"))]
        self.irq_on_in = []                   # (instant, PC) : interruptions actives là
        self.next_irq = self.IRQ_US
        self.irq_pending = False
        self.n_isr = 0
        self.isr_log = []                     # (instant, PC) des interruptions servies

    # --- interruptions du CPC ------------------------------------------------
    # Le firmware appelé par le jumpblock (LOW JUMP) réactive les interruptions
    # (SOFT968, chapitre 11).  L'interruption du temps tombe toutes les 1/300 s
    # (le Gate Array la garde en attente tant qu'elles sont coupées) ; le
    # gestionnaire du firmware dure environ 150 µs, et 1 ms une fois sur 6
    # (balayage du clavier, qui laisse le port A du PPI en sortie et l'AY sur
    # le registre 14).  Durées estimées.
    IRQ_US, ISR_US, ISR_SCAN_US = 3333, 150, 1000

    def _firmware(self, name):
        super()._firmware(name)
        self.m.iff1 = self.m.iff2 = 1         # LOW JUMP : interruptions actives

    def step(self):
        pc = self.m.pc
        if self.m.iff1 and any(a <= pc < b for a, b in self.no_irq) \
                and not (self.mem[pc] == 0xC9 and self.mem[pc - 1] == 0xFB):   # (EI : RET de sortie)
            if not self.irq_on_in or self.irq_on_in[-1][1] != pc:
                self.irq_on_in.append((self.t, pc))
        if self.t >= self.next_irq:
            self.irq_pending = True
            self.next_irq += ((self.t - self.next_irq) // self.IRQ_US + 1) * self.IRQ_US
        if self.irq_pending and self.m.iff1:
            self.irq_pending = False
            self.n_isr += 1
            self.isr_log.append((self.t, self.m.pc))
            if self.n_isr % 6:
                self.t += self.ISR_US
            else:
                self.t += self.ISR_SCAN_US
                self.ay_sel, self.ppi_a_input, self.ppi_a, self.ppi_c = 14, False, 0x00, 0x09
        super().step()

    def _blank80(self):
        self.screen = [[" "] * 80 for _ in range(25)]
        self.cur = [1, 1]

    def fw_SCR_SET_MODE(self):
        super().fw_SCR_SET_MODE()
        self._blank80()

    def fw_SCR_SET_OFFSET(self):
        self._corrupt("af", "hl")

    # Durées réalistes (estimées) du firmware en mode 2, en plus des 50 NOP
    # comptés par cpcsim : c'est pendant ces affichages que le récepteur est
    # sourd.
    TXT_COST, CURSOR_COST = 600, 150

    def fw_TXT_SET_CURSOR(self):
        super().fw_TXT_SET_CURSOR()
        self.t += self.CURSOR_COST

    def fw_TXT_GET_CURSOR(self):
        self.m.h, self.m.l = self.cur
        self._corrupt("af")

    def fw_TXT_OUTPUT(self):
        self.t += self.TXT_COST
        col, row = self.cur
        if col > 80:
            col, row = 1, row + 1
        if 1 <= row <= 25:
            self.screen[row - 1][col - 1] = chr(self.m.a) if 32 <= self.m.a < 127 else "#"
        self.cur = [col + 1, row]

    def _in(self, port):
        if (port >> 8) & 0xFF == 0xF4 and not self.ppi_a_input:
            return self.ppi_a                 # port A en sortie : relit le dernier octet écrit
        if (port >> 8) & 0xFF == 0xF5:
            v = 0x3E
            for bit, line in self.lines.items():
                v |= (1 if line is None else line.level(self.t)) << bit
            return v
        if self.space_at is not None or self.key_events:
            keys = {k for a, b, k in self.key_events if a <= self.t < b}
            if self.space_at is not None and self.space_at <= self.t < self.space_at + self.space_len:
                keys.add(cpcsim.KEY_SPACE)
            self.keys = keys
        return super()._in(port)

    def var(self, name, n=1):
        v = self.peek(self.addr(name), n)
        return v[0] if n == 1 else int.from_bytes(v, "little")

    def to_menu(self):
        self.m.iff1 = self.m.iff2 = 1
        self.m.pc = self.addr("START")
        self.run_until("MENU_KEY")

    def menu(self, key, until="MENU_KEY", limit=60_000_000):
        self.chars = [ord(key)]
        self.step()
        self.run_until(until, limit)

    def start_test(self, key):
        """Depuis le menu jusqu'au récepteur du test 3 ou 4."""
        self.to_menu()
        self.chars = [ord(key)]
        self.step()
        self.run_until("RX_IDLE")
        return self.t


def period(note):
    return min(4095, round(1_000_000 / (16 * 440 * 2 ** ((note - 69) / 12))))


def playing(t0):
    """Jeu réel au clavier, statut implicite : accord plaqué (notes à 4 ms),
    relâché (3 ms), legato (Note Off 3 ms après la note suivante), staccato."""
    chunks = [(0, [0x90, 60, 90]), (4, [64, 85]), (8, [67, 80]),
              (150, [60, 0]), (153, [64, 0]), (156, [67, 0]),
              (300, [62, 100]), (420, [64, 100]), (423, [62, 0]), (540, [64, 0]),
              (600, [65, 110]), (640, [65, 0])]
    ev = []
    for ms, data in chunks:
        ev += stream(data, t0 + ms * 1000)
    return ev


def with_clock(events, t_start, t_end, period_us=20833.0):
    """Ajoute l'horloge MIDI (F8, 120 BPM) entre les octets, comme un clavier."""
    busy = sorted(events)
    out = list(busy)
    t = t_start
    while t < t_end:
        moved = True
        while moved:
            moved = False
            for ts, _ in busy:
                if ts - 320 < t < ts + 320:
                    t, moved = ts + 320, True
        out.append((t, 0xF8))
        busy.append((t, 0xF8))
        t += period_us
    return sorted(out)


def keyboard(seed, dur_s, gap_ms, clock=True, mtc=False):
    """Jeu aléatoire d'un clavier en statut implicite (Note Off = vélocité 0),
    avec horloge F8 (120 BPM) et/ou time code F1 xx (100 / s) intercalés
    entre les messages ; après F1, le clavier renvoie le statut (norme MIDI).
    -> (octets horodatés, messages de canal attendus, fin)"""
    import random
    rnd = random.Random(seed)
    ev, t = [], 20_000
    while t < dur_s * 1e6:
        n = rnd.randint(48, 84)
        ev.append((t, 1, (n, rnd.randint(40, 127))))
        ev.append((t + rnd.randint(int(gap_ms * 600), int(gap_ms * 2500)), 1, (n, 0)))
        t += rnd.randint(int(gap_ms * 600), int(gap_ms * 1400))
    k = 0.0
    while clock and k < dur_s * 1e6 + 300_000:
        ev.append((k, 0, "F8"))
        k += 20833.3
    k, q = 3000.0, 0
    while mtc and k < dur_s * 1e6 + 300_000:
        ev.append((k, 0, ("F1", (q % 8) << 4 | rnd.randint(0, 15))))
        k, q = k + 10_000, q + 1
    ev.sort(key=lambda e: (e[0], e[1]))
    out, expect, t_free, rs_ok = [], [], 0.0, False
    for te, _, what in ev:
        start = max(te, t_free)
        if what == "F8":
            data = [0xF8]
        elif what[0] == "F1":
            data, rs_ok = [0xF1, what[1]], False
        else:
            data = ([0x90] if not rs_ok else []) + list(what)
            rs_ok = True
            expect.append((0x90, what[0], what[1]))
        out += [(start + i * 320, b) for i, b in enumerate(data)]
        t_free = start + len(data) * 320
    return out, expect, t_free


PLAYING_BYTES = 25
PLAYING_VOLUMES = [11, 10, 10, 0, 12, 12, 0, 13, 0]     # registre 8 de l'AY


class Receiver(unittest.TestCase):
    """Récepteur en direct (rx_run), sans affichage : octets dans RING."""

    def receive(self, data, bit=6, bit_us=32.0, rise=0.0, invert=False, phase=0.0,
                gap_us=0.0):
        cpc = MidiCPC()
        cpc.poke(cpc.addr("INP_MASK"), [1 << bit])
        if invert:                              # repos à 0 dès rx_setup
            cpc.lines[bit] = Line(invert=True)
        cpc.call("RX_SETUP")
        h = cpc.addr("REC_KEYS")                # traitement minimal : clavier
        cpc.poke(cpc.addr("RX_HANDLER"), [h & 0xFF, h >> 8])
        t0 = cpc.t + 2000 + phase
        cpc.lines[bit] = Line(stream(data, t0, bit_us, gap_us), bit_us, rise, invert)
        cpc.space_at = t0 + len(data) * (10 * bit_us + gap_us) + 5000
        cpc.call("RX_RUN", limit=5_000_000)
        return cpc, cpc.peek(cpc.addr("RING"), len(data)), cpc.var("RX_ERRS", 2)

    def check(self, data, **kw):
        cpc, got, errs = self.receive(data, **kw)
        self.assertEqual((got.hex(" "), errs), (bytes(data).hex(" "), 0), kw)
        self.assertEqual(cpc.peek(cpc.addr("RING") + len(data), 1), b"\0", "octet en trop")

    def test_note_on_off(self):
        self.check([0x90, 0x3C, 0x64, 0x80, 0x3C, 0x40])

    def test_every_byte_value(self):
        self.check(list(range(0, 256, 3)) + [0xFF, 0x00, 0xAA, 0x55])

    def test_detection_phase(self):
        """Le start peut tomber n'importe où entre deux lectures (12 µs au plus)."""
        for phase in range(0, 13):
            self.check([0x90, 0x40, 0x7F, 0x55, 0xAA], phase=phase + 0.5)

    def test_speed_tolerance(self):
        """Norme MIDI : +-1 %.  On tient +-3 %, phase quelconque."""
        for bit_us in (32 * 0.97, 32 * 1.03):
            for phase in (0.5, 4.5, 8.5, 12.5):
                self.check([0x90, 0x3C, 0x64, 0xF0, 0x0F, 0x80], bit_us=bit_us, phase=phase)

    def test_slow_rising_edge(self):
        """6N138 : le retour au repos (front montant) arrive en retard."""
        for rise in (2.0, 5.0, 8.0):
            for phase in (0.5, 6.5, 12.5):
                self.check([0x90, 0x3C, 0x64, 0x00, 0xFF], rise=rise, phase=phase)

    def test_cassette_inverted(self):
        """Entrée cassette, signal inversé par l'étage d'entrée : repos à 0."""
        cpc, got, errs = self.receive([0x90, 0x3C, 0x64], bit=7, invert=True)
        self.assertEqual(cpc.var("RX_IDLEV"), 0)
        self.assertEqual((got.hex(" "), errs), ("90 3c 64", 0))

    def test_chord_running_status(self):
        """Accord en statut implicite : 7 octets collés."""
        self.check([0x90, 0x3C, 0x64, 0x40, 0x64, 0x43, 0x64])

    def test_framing_error_counted(self):
        cpc = MidiCPC()
        cpc.poke(cpc.addr("INP_MASK"), [0x40])
        cpc.call("RX_SETUP")
        h = cpc.addr("REC_KEYS")
        cpc.poke(cpc.addr("RX_HANDLER"), [h & 0xFF, h >> 8])
        t0 = cpc.t + 2000
        line = Line()
        line.times, line.levels = [t0, t0 + 400, t0 + 1500], [0, 1, 0]   # trop long
        line.times += [t0 + 1600]
        line.levels += [1]
        cpc.lines[6] = line
        cpc.space_at = t0 + 6000
        cpc.call("RX_RUN", limit=5_000_000)
        self.assertGreaterEqual(cpc.var("RX_ERRS", 2), 1)


class Capture(unittest.TestCase):
    def capture(self, lines):
        cpc = MidiCPC()
        t0 = cpc.t
        for bit, events in lines.items():
            cpc.lines[bit] = Line([(t0 + t, b) for t, b in events]) if events is not None else None
        cpc.call("CAPTURE", b=0xF5, hl=0x4000, de=100, limit=2_000_000)
        cpc.call("ANALYSE_ALL", limit=20_000_000)
        return cpc

    def result(self, cpc, name):
        base = cpc.addr(name)
        raw = cpc.peek(base, 16)
        nb = raw[7]
        return {"idle": raw[0], "edges": raw[1] | raw[2] << 8, "min0": raw[3] | raw[4] << 8,
                "min1": raw[5] | raw[6] << 8, "nb": nb, "ferr": raw[8] | raw[9] << 8,
                "bytes": cpc.peek(base + 16, nb)}

    def test_two_inputs(self):
        notes = [0x90, 0x3C, 0x64]
        off = [0x80, 0x3C, 0x40]
        ev = stream(notes, 5) + stream(off, 60_000)
        cpc = self.capture({6: ev, 7: stream([0xC0, 0x05], 1000)})
        busy, cas = self.result(cpc, "ST_BUSY"), self.result(cpc, "ST_CAS")
        self.assertEqual(busy["bytes"].hex(" "), "90 3c 64 80 3c 40")
        self.assertEqual((busy["idle"], busy["ferr"]), (1, 0))
        self.assertEqual(busy["min0"], 4)              # 32 µs = 4 échantillons
        self.assertIn(busy["min1"], (4, 5))
        self.assertEqual(cas["bytes"].hex(" "), "c0 05")
        # Verdicts et messages à l'écran (entrée choisie : BUSY)
        cpc.poke(cpc.addr("INP_MASK"), [0x40])
        cpc.call("SHOW_RESULTS")
        text = cpc.screen_text()
        self.assertIn("NOTE ON   C 4  VEL 100   CANAL   1", text)
        self.assertIn("NOTE OFF  C 4", text)
        self.assertEqual(cpc.row(10)[29:36].strip(), "OK")
        self.assertEqual(cpc.row(10)[49:56].strip(), "OK")

    def test_nothing_and_noise(self):
        noise = Line()
        noise.times = [100.0 * k for k in range(1, 500)]
        noise.levels = [k & 1 for k in range(1, 500)]
        cpc = MidiCPC()
        cpc.lines[7] = noise
        cpc.call("CAPTURE", b=0xF5, hl=0x4000, de=100, limit=2_000_000)
        cpc.call("ANALYSE_ALL", limit=20_000_000)
        cas, busy = self.result(cpc, "ST_CAS"), self.result(cpc, "ST_BUSY")
        self.assertEqual(busy["edges"], 0)
        self.assertGreater(cas["edges"], 400)
        cpc.call("SHOW_RESULTS")
        self.assertEqual(cpc.row(10)[49:56].strip(), "RIEN")

    def test_trace_draws(self):
        cpc = self.capture({6: stream([0x90, 0x3C, 0x64], 5), 7: None})
        cpc.chars = [ord(" ")]
        cpc.call("TRACE")
        # bande 1 : BUSY sur les lignes de texte 5 (haut) et 6 (bas), pixels 2-3
        hi = cpc.peek(0xC000 + 5 * 80 + 0x1000, 80)
        lo = cpc.peek(0xC000 + 6 * 80 + 0x1000, 80)
        self.assertTrue(any(hi) and any(lo))
        self.assertEqual(hi[60:], bytes([0xFF] * 20))   # repos ensuite


class FromMenu(unittest.TestCase):
    def start(self):
        cpc = MidiCPC()
        cpc.to_menu()
        self.assertIn("MIDITEST v1.1", cpc.row(1))
        return cpc

    def test_sonde(self):
        cpc = self.start()
        t0 = cpc.t
        cpc.lines[6] = Line(stream([0x90, 0x3C, 0x64] * 120, t0 + 1000, gap_us=2000))
        cpc.space_at = t0 + 900_000                     # (l'écran SONDE prend 0,3 s)
        cpc.space_len = 500_000                         # SONDE lit le clavier toutes les 0,15 s
        shot = []
        cpc.on_key_read = lambda c: shot.append(c.screen[:]) if c.t < c.space_at else None
        cpc.menu("1")
        # la dernière fenêtre affichée a vu des fronts sur BUSY, aucun sur cassette
        cas, busy = ("".join(shot[-1][6]), "".join(shot[-1][8]))
        self.assertEqual(cas[18], "1")
        self.assertEqual(int(cas[40:47]), 0)
        self.assertGreater(int(busy[40:47]), 100)

    def test_reception(self):
        cpc = self.start()
        self.assertIn("BUSY", cpc.row(17))              # entrée par défaut
        cpc.chars = [ord("3")]
        cpc.step()
        cpc.run_until("RX_IDLE")
        t0 = cpc.t
        data = [0xFE] + [0x90, 0x3C, 0x64] + [0xB0, 0x01, 0x20] + [0xE0, 0x00, 0x40] + \
               [0xC0, 0x05] + [0x80, 0x3C, 0x40]
        ev = []
        for i, chunk in enumerate([data[0:1], data[1:4], data[4:7], data[7:10], data[10:12],
                                   data[12:15]]):
            ev += stream(chunk, t0 + 2000 + i * 60_000)
        cpc.lines[6] = Line(ev)
        cpc.space_at = t0 + 420_000
        cpc.run_until("MENU_KEY", 60_000_000)
        # le menu a été réaffiché : on regarde ce que RECEPTION a noté
        self.assertEqual(cpc.var("RX_COUNT", 2), 15)
        self.assertEqual(cpc.var("RX_ERRS", 2), 0)
        self.assertEqual(cpc.var("CNT_FE", 2), 1)

    def test_reception_screen(self):
        cpc = self.start()
        cpc.chars = [ord("3")]
        cpc.step()
        cpc.run_until("RX_IDLE")
        t0 = cpc.t
        cpc.lines[6] = Line(stream([0x90, 0x3C, 0x64], t0 + 2000) +
                            stream([0xB0, 0x01, 0x20], t0 + 80_000))
        cpc.space_at = t0 + 1_600_000                   # affichage après 1 s de silence
        seen = []
        cpc.on_key_read = lambda c: seen.append(c.screen_text()) if c.t < c.space_at else None
        cpc.run_until("MENU_KEY", 60_000_000)
        text = seen[-1]
        self.assertIn("90 3C 64    NOTE ON   C 4  VEL 100   CANAL   1", text)
        self.assertIn("B0 01 20    CONTROLE   1 =  32   CANAL   1", text)
        rows = text.split("\n")
        self.assertTrue(rows[0].rstrip().endswith("entree : BUSY"), rows[0])
        self.assertEqual(rows[22][39:43], "F8  ", rows[22])

    def test_jouer(self):
        cpc = self.start()
        cpc.chars = [ord("4")]
        cpc.step()
        cpc.run_until("RX_IDLE")
        t0 = cpc.t
        cpc.lines[6] = Line(stream([0x90, 0x3C, 0x64], t0 + 2000) +
                            stream([0x90, 0x3E, 0x7F], t0 + 50_000) +
                            stream([0x80, 0x3C, 0x00], t0 + 80_000) +     # pas celle qui sonne
                            stream([0x3E, 0x00], t0 + 110_000))          # statut implicite : off
        cpc.space_at = t0 + 300_000
        start = len(cpc.ay_writes)
        cpc.run_until("MENU_KEY", 60_000_000)
        w = [(r, v) for _, r, v in cpc.ay_writes[start:]]
        p60, p62 = period(60), period(62)
        self.assertEqual(w[:3], [(0, p60 & 255), (1, p60 >> 8), (8, 100 >> 3)])     # CARRE
        self.assertEqual(w[3:6], [(0, p62 & 255), (1, p62 >> 8), (8, 15)])
        self.assertEqual(w[6], (8, 0))                  # 62 relâchée (une écriture, comme la v1)
        self.assertEqual(w[7:], [(8, 0), (9, 0), (7, 0x3F)])    # silence en sortant
        # le son part peu après la fin du message (silence de 448 µs)
        t_on = [t for t, r, v in cpc.ay_writes[start:] if r == 8][0]
        self.assertLess(t_on - (t0 + 2000 + 3 * 320), 1500)


class RealPlaying(unittest.TestCase):
    """Le récepteur ne doit pas être sourd pendant qu'on joue."""

    def test_jouer(self):
        cpc = MidiCPC()
        t0 = cpc.start_test("4")
        cpc.lines[6] = Line(playing(t0 + 2000))
        cpc.space_at = t0 + 1_500_000
        start = len(cpc.ay_writes)
        cpc.run_until("MENU_KEY", 200_000_000)
        vols = [v for _, r, v in cpc.ay_writes[start:] if r == 8]
        self.assertEqual((cpc.var("RX_COUNT", 2), cpc.var("RX_ERRS", 2)), (PLAYING_BYTES, 0))
        self.assertEqual(vols, PLAYING_VOLUMES + [0])

    def test_reception(self):
        cpc = MidiCPC()
        t0 = cpc.start_test("3")
        cpc.lines[6] = Line(playing(t0 + 2000))
        cpc.space_at = t0 + 3_500_000
        seen = []
        cpc.on_key_read = lambda c: seen.append(c.screen_text()) if c.t < c.space_at else None
        cpc.run_until("MENU_KEY", 200_000_000)
        self.assertEqual((cpc.var("RX_COUNT", 2), cpc.var("RX_ERRS", 2)), (PLAYING_BYTES, 0))
        text = seen[-1]
        self.assertEqual(text.count("NOTE ON"), 6, text)
        self.assertEqual(text.count("NOTE OFF"), 6, text)

    def test_reception_replay_during_display(self):
        """Le clavier rejoue pendant l'affichage : l'affichage s'arrête,
        au plus les deux premiers messages de la reprise (5 octets) sont
        perdus (passés en entier, jamais lus à moitié) ; le menu se réaffiche
        ensuite correctement."""
        cpc = MidiCPC()
        t0 = cpc.start_test("3")
        shows = []
        h = cpc.addr("SHOW_LOG")
        step = cpc.step

        def spy():
            if cpc.m.pc == h:
                shows.append(cpc.t - t0)
            step()
        cpc.step = spy
        first = playing(t0 + 2000)
        cpc.lines[6] = Line(first)
        # on cherche l'instant où l'affichage commence, puis on rejoue 20 ms après
        cpc.space_at = None
        while not shows:
            cpc.step()
        again = playing(t0 + shows[0] + 20_000)
        cpc.lines[6] = Line(first + again)
        cpc.space_at = t0 + shows[0] + 3_000_000
        cpc.run_until("MENU_KEY", 300_000_000)
        got = cpc.var("RX_COUNT", 2)
        self.assertGreaterEqual(got, 2 * PLAYING_BYTES - 5, (got, cpc.var("RX_ERRS", 2)))
        self.assertEqual(cpc.var("RX_ERRS", 2), 0)
        self.assertIn("MIDITEST v1.1", cpc.row(1))     # (abort remis à 0)
        self.assertIn("4  JOUER", cpc.row(14))

    def test_jouer_replay_after_rest(self):
        """Reprise juste après l'affichage de JOUER (1 s de silence)."""
        cpc = MidiCPC()
        t0 = cpc.start_test("4")
        first = playing(t0 + 2000)
        again = playing(t0 + 2000 + 640_000 + 1_000_000 + 15_000)   # pendant l'affichage
        cpc.lines[6] = Line(first + again)
        cpc.space_at = t0 + 4_000_000
        start = len(cpc.ay_writes)
        cpc.run_until("MENU_KEY", 300_000_000)
        got = cpc.var("RX_COUNT", 2)
        self.assertGreaterEqual(got, 2 * PLAYING_BYTES - 1, (got, cpc.var("RX_ERRS", 2)))
        vols = [v for _, r, v in cpc.ay_writes[start:] if r == 8]
        self.assertEqual(vols[:len(PLAYING_VOLUMES)], PLAYING_VOLUMES)
        self.assertEqual(vols[-1], 0)


class Interrupts(unittest.TestCase):
    """Le firmware réactive les interruptions à chaque affichage : elles
    doivent être recoupées avant le retour au récepteur et avant la lecture
    du clavier.  Sinon, sur le vrai CPC : erreurs après la première pause,
    puis retour tout seul au menu (le balayage clavier du firmware tombe au
    milieu de la lecture d'ESPACE)."""

    def session(self, key, pauses, clock=False, returns=()):
        cpc = MidiCPC()
        t0 = cpc.start_test(key)
        ev, t = [], t0 + 2000
        for pause in pauses:                  # jeu, pause (affichage), jeu...
            ev += playing(t)
            t += 700_000 + pause
        end = t + 1_500_000
        cpc.lines[6] = Line(with_clock(ev, t0 + 500, end) if clock else ev)
        cpc.key_events = [(t0 + r, t0 + r + 120_000, cpcsim.KEY_RETURN) for r in returns]
        cpc.space_at = end
        cpc.run_until("MENU_KEY", 2_000_000_000)
        return cpc, t0, end

    def check(self, cpc, end, n_bytes):
        self.assertGreaterEqual(cpc.t, end, "le test a quitté tout seul")
        self.assertEqual(cpc.irq_on_in, [], "interruptions actives dans le récepteur")
        self.assertEqual(cpc.var("RX_ERRS", 2), 0)
        # un message qui commence pendant un traitement passe en entier
        # (Sautes) : au plus un dans la séance
        got = cpc.var("RX_COUNT", 2) - cpc.var("CNT_F8", 2)
        self.assertGreaterEqual(got, n_bytes - 3, (got, cpc.var("RX_SKIPS", 2)))
        self.assertLessEqual(cpc.var("RX_SKIPS", 2), 1)
        self.assertGreater(cpc.n_isr, 0, "(aucun affichage : test sans objet)")

    def test_jouer_pauses(self):
        """Sans horloge : affichage pendant chaque pause d'1 s."""
        cpc, t0, end = self.session("4", [1_600_000] * 4)
        self.check(cpc, end, 4 * PLAYING_BYTES)

    def test_reception_pauses(self):
        cpc, t0, end = self.session("3", [2_500_000] * 3)
        self.check(cpc, end, 3 * PLAYING_BYTES)

    def test_jouer_return_with_clock(self):
        """Horloge permanente (jamais de silence) : RETURN pendant les pauses."""
        cpc, t0, end = self.session("4", [1_000_000] * 3, clock=True,
                                    returns=(1_000_000, 2_700_000))
        self.check(cpc, end, 3 * PLAYING_BYTES)

    def test_reception_return_with_clock(self):
        cpc, t0, end = self.session("3", [1_000_000] * 3, clock=True,
                                    returns=(1_000_000, 2_700_000))
        self.check(cpc, end, 3 * PLAYING_BYTES)


class RealKeyboard(unittest.TestCase):
    """Jeu aléatoire avec horloge ou time code (le cas du clavier réel).

    Limite connue du récepteur de la v1 : un message qui commence pendant un
    traitement (0,1 à 0,6 ms après chaque message, horloge, time code) est
    perdu.  La v1 le lisait alors à partir de son milieu : faux statut, et
    sans time code (qui fait renvoyer le statut toutes les 10 ms) toutes les
    notes suivantes étaient perdues ou fausses.  La v1.1 le laisse passer en
    entier : jamais de note fausse."""

    def run_keyboard(self, **kw):
        import difflib
        events, expect, end = keyboard(1, 2, **kw)
        cpc = MidiCPC()
        t0 = cpc.start_test("4")
        cpc.lines[6] = Line([(t0 + 5000 + t, b) for t, b in events])
        cpc.space_at = t0 + 5000 + end + 1_500_000
        got, h = [], cpc.addr("PLAY_MSG")
        rs, d1, d2 = cpc.addr("MP_RS"), cpc.addr("MP_D1"), cpc.addr("MP_D2")
        step = cpc.step

        def spy():
            if cpc.m.pc == h and cpc.mem[rs] & 0xF0 in (0x80, 0x90):
                got.append((cpc.mem[rs], cpc.mem[d1], cpc.mem[d2]))
            step()
        cpc.step = spy
        cpc.run_until("MENU_KEY", 2_000_000_000)
        sm = difflib.SequenceMatcher(a=expect, b=got, autojunk=False)
        ok = sum(m.size for m in sm.get_matching_blocks())
        return len(expect), len(expect) - ok, len(got) - ok, cpc.var("RX_ERRS", 2)

    def test_normal_with_time_code(self):
        n, missed, wrong, errs = self.run_keyboard(gap_ms=120, clock=False, mtc=True)
        self.assertEqual(wrong, 0)
        self.assertLessEqual(missed, max(2, n // 20), (n, missed, errs))

    def test_fast_with_time_code(self):
        n, missed, wrong, errs = self.run_keyboard(gap_ms=60, clock=False, mtc=True)
        self.assertEqual(wrong, 0)
        self.assertLessEqual(missed, n // 12, (n, missed, errs))

    def test_fast_with_clock_never_wrong(self):
        """Horloge seule (pas de statut renvoyé) : des notes peuvent manquer,
        jamais une fausse (la v1 en jouait des dizaines)."""
        n, missed, wrong, errs = self.run_keyboard(gap_ms=60, clock=True)
        self.assertEqual(wrong, 0, (n, missed, errs))


class Chiptune(unittest.TestCase):
    """JOUER : 8 sons, une voix, flèches, programme, RETURN."""

    def start(self):
        cpc = MidiCPC()
        t0 = cpc.start_test("4")
        return cpc, t0, len(cpc.ay_writes)

    def run_jouer(self, cpc, events, until):
        cpc.lines[6] = Line(events)
        cpc.space_at = until
        shot = []
        cpc.on_key_read = lambda c: shot.append(c.screen_text()) if c.t < c.space_at else None
        cpc.run_until("MENU_KEY", 400_000_000)
        return shot[-1] if shot else ""

    def test_one_voice_no_return(self):
        """Une voix : chaque note remplace la précédente, rien ne « reprend »."""
        cpc, t0, w0 = self.start()
        ev = (stream([0x90, 60, 100], t0 + 2000) + stream([62, 100], t0 + 100_000) +
              stream([62, 0], t0 + 200_000) + stream([60, 0], t0 + 300_000))
        self.run_jouer(cpc, ev, t0 + 600_000)
        tones = [v for _, r, v in cpc.ay_writes[w0:] if r == 0]
        self.assertEqual(tones, [period(60) & 255, period(62) & 255])
        vols = [v for _, r, v in cpc.ay_writes[w0:] if r == 8]
        self.assertEqual(vols, [12, 12, 0, 0])          # 62 relâchée : silence ; 60 : rien

    def test_program_change_buzzer(self):
        cpc, t0, w0 = self.start()
        ev = stream([0xC0, 3], t0 + 2000) + stream([0x90, 48, 100], t0 + 50_000)
        screen = self.run_jouer(cpc, ev, t0 + 300_000)
        w = [(r, v) for _, r, v in cpc.ay_writes[w0:]]
        self.assertEqual(cpc.var("INST"), 3)
        self.assertIn((7, 0x3F), w)
        self.assertIn((13, 0x08), w)                    # dents de scie
        ep = period(48) >> 4
        i = w.index((13, 0x08))
        self.assertEqual(w[i + 1:i + 4], [(11, ep & 255), (12, ep >> 8), (8, 0x10)])
        rows = screen.split("\n")
        self.assertEqual((rows[9][2], rows[12][2]), (" ", ">"), screen)   # repère sur BUZZER

    def test_arrow_down_selects_octave(self):
        cpc, t0, w0 = self.start()
        cpc.key_events = [(t0 + 50_000, t0 + 400_000, cpcsim.KEY_DOWN)]
        ev = stream([0x90, 60, 100], t0 + 600_000)
        screen = self.run_jouer(cpc, ev, t0 + 900_000)
        self.assertEqual(cpc.var("INST"), 1)
        w = [(r, v) for _, r, v in cpc.ay_writes[w0:]]
        p = period(60)
        i = w.index((0, p & 255))
        self.assertEqual(w[i:i + 6], [(0, p & 255), (1, p >> 8), (2, (p >> 1) & 255),
                                      (3, p >> 9), (8, 12), (9, 10)])
        rows = screen.split("\n")
        self.assertEqual((rows[9][2], rows[10][2]), (" ", ">"), screen)

    def test_pince_rings_after_release(self):
        cpc, t0, w0 = self.start()
        ev = (stream([0xC0, 6], t0 + 2000) + stream([0x90, 60, 100], t0 + 50_000) +
              stream([60, 0], t0 + 150_000))
        self.run_jouer(cpc, ev, t0 + 400_000)
        w = [(r, v) for t, r, v in cpc.ay_writes[w0:] if t > t0 + 50_000]
        self.assertEqual(w[:4], [(0, period(60) & 255), (1, period(60) >> 8), (13, 0), (8, 0x10)])
        self.assertNotIn((8, 0), w[:-3])                # pas coupée au relâchement

    def test_return_shows_with_clock(self):
        """Horloge permanente : rien ne s'affiche seul ; RETURN affiche."""
        cpc, t0, w0 = self.start()
        ev = with_clock(playing(t0 + 2000), t0 + 500, t0 + 2_600_000)
        cpc.key_events = [(t0 + 1_500_000, t0 + 1_650_000, cpcsim.KEY_RETURN)]
        screen = self.run_jouer(cpc, ev, t0 + 2_600_000)
        vols = [v for _, r, v in cpc.ay_writes[w0:] if r == 8]
        self.assertEqual(vols, PLAYING_VOLUMES + [0])
        self.assertEqual(cpc.var("RX_ERRS", 2), 0)
        self.assertIn("Derniere note : F 4  VEL 110", screen)

    def test_enter_shows_reception_with_clock(self):
        cpc = MidiCPC()
        t0 = cpc.start_test("3")
        cpc.lines[6] = Line(with_clock(playing(t0 + 2000), t0 + 500, t0 + 3_000_000))
        cpc.key_events = [(t0 + 1_500_000, t0 + 1_650_000, KEY_ENTER)]
        cpc.space_at = t0 + 3_000_000
        seen = []
        cpc.on_key_read = lambda c: seen.append(c.screen_text()) if c.t < c.space_at else None
        cpc.run_until("MENU_KEY", 400_000_000)
        text = seen[-1]
        self.assertEqual(cpc.var("RX_ERRS", 2), 0)
        self.assertEqual((text.count("NOTE ON"), text.count("NOTE OFF")), (6, 6), text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
