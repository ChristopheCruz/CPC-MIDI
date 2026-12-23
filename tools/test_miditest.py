"""Tests de MIDITEST sur le CPC simulé (tools/cpcsim.py, durées CPC en NOP).

Un signal MIDI (sortie RX du module : 1 au repos, start = 0, 8 bits poids
faible en premier, stop = 1) est présenté sur le bit 7 (cassette) ou le
bit 6 (BUSY) du port B du PPI, au microseconde près.  On vérifie :
- la réception en direct (phases, vitesse +-3 %, fronts montants en retard
  comme avec un 6N138, polarité inversée, octets collés) ;
- la capture et son analyse (octets, erreurs, impulsions, verdict) ;
- les tests complets depuis le menu (SONDE, RECEPTION, JOUER, tracé), l'écran
  étant relu dans la mémoire vidéo avec la police du programme ;
- que le firmware ne sert plus, et que les interruptions restent coupées
  dans le récepteur ;
- les 24 sons de JOUER : ce qui est écrit dans l'AY, et le temps que prend
  chaque appel (le Pro Micro laisse 2 ms après chaque message).

    python tools/test_miditest.py          (après build.sh ; pip install z80)
    MIDITEST_LANGUE=en python tools/test_miditest.py     la disquette anglaise
"""
import bisect
import math
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, HERE)
import amsdsk  # noqa: E402
import cpcsim  # noqa: E402
import gen_screen  # noqa: E402
import lang  # noqa: E402

VERSION = "MIDITEST v1.2"
KEY_ENTER = 6                                 # ENTER du pavé (ligne 0, bit 6)
KEY_T, KEY_C, KEY_E = 51, 62, 58
CHIFFRES = {"1": 64, "2": 65, "3": 57, "4": 56}


def lire_police(langue):
    """La police de cette langue (police.asm) -> {code: 8 octets}"""
    source = os.path.join(ROOT, "src") if langue == "fr" else lang.dossier(langue)
    with open(os.path.join(source, "police.asm"), encoding="utf-8") as fh:
        lignes = [li.split(";")[0] for li in fh if li.strip().startswith("db ")]
    return {32 + n: bytes(int(x, 16) for x in re.findall("#([0-9a-f]{2})", li))
            for n, li in enumerate(lignes)}


SIGNES = dict(zip(range(0x90, 0x9D), "┌┐└┘─│■·↑↓←→╌"))
JAUNE, CYAN, BLANC = 1, 2, 3
# les 27 couleurs du CPC, numéros du Gate Array
COULEURS = bytes.fromhex("5444555c585d4c454d5646575e405f4e474f5242535a595b4a434b")


def caractere(code):
    if code < 128:
        return chr(code)
    return SIGNES.get(code) or bytes([0xC3, code]).decode("utf-8")


def _cases():
    """Les 16 octets d'un caractère du mode 1 -> (caractère, encre, fond)."""
    cases = {}
    for encre, fond in ((3, 0), (1, 0), (2, 0), (0, 1), (0, 2)):
        for code, dessin in POLICE.items():
            if code > 32 and not any(dessin):
                continue
            octets = bytearray()
            for li in dessin:
                for bits in (li >> 4, li & 15):
                    haut = (bits if encre & 1 else 0) | (~bits & 15 if fond & 1 else 0)
                    bas = (bits if encre & 2 else 0) | (~bits & 15 if fond & 2 else 0)
                    octets.append(haut << 4 | bas)
            cases.setdefault(bytes(octets), (caractere(code), encre, fond))
    return cases


def choisir(langue):
    """La disquette à essayer : fr, en ou es (tools/lang.py)."""
    global LANGUE, DSK, SYM, POLICE, CASES
    LANGUE, DSK, SYM, POLICE = langue, lang.dsk(langue), lang.symboles(langue), lire_police(langue)
    CASES = _cases()


def T(francais):
    """Un texte de l'écran, tel que dans le source, dans la langue essayée."""
    return lang.texte(francais, LANGUE).replace("Ó", "ó")       # (même dessin)


choisir(os.environ.get("MIDITEST_LANGUE", "fr"))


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


def reveille(events):
    """Comme le Pro Micro : un octet sans effet, puis 2 ms, avant chaque
    message qui suit un silence ; et le statut, s'il était implicite.  (En
    direct, un message peut commencer pendant un appel du programme et se
    perdre : les essais des sons n'ont pas à dépendre de cette chance.)"""
    out, fin, statut = [], -1e9, None
    for t, o in events:
        debut = t - (320 if o < 0x80 else 0)
        if t - fin > 6_000:
            out.append((debut - 2_320, 0x80))
            if o < 0x80:
                out.append((debut, statut))
        out.append((t, o))
        statut, fin = o if o >= 0x80 else statut, t + 320
    return out


class MidiCPC(cpcsim.CPC):
    """Le CPC simulé, avec ce que MIDITEST v1.2 utilise à la place du
    firmware : retour de trame (port B, bit 0), interruptions du Gate Array
    toutes les 52 lignes, modes, encres et CRTC."""
    TRAME, VSYNC, IRQ = 19968, 512, 3328       # µs : 312 lignes, 8 lignes, 52 lignes

    def __init__(self):
        binary = amsdsk.read_file(DSK, "MIDITEST.BIN")
        super().__init__(binary, cpcsim.read_symbols(SYM), load=0x0400)
        self.lines = {7: None, 6: None}
        self.space_at = None
        self.space_len = 150_000
        self.key_events = []                  # (début, fin, touche) en µs
        a = self.addr
        self.strict = [(a("RX_RUN"), a("RX_COUNTERS")), (a("CAPTURE"), a("ANALYSE_ALL"))]
        # zones où les interruptions doivent toujours être coupées : le
        # récepteur (après son DI d'entrée), l'attente de repos qui suit un
        # affichage et la lecture du clavier
        self.no_irq = [(a("RX_RUN") + 1, a("RX_COUNTERS")), (a("SETTLE"), a("RX_SETUP"))]
        self.irq_on_in = []                   # (instant, PC) : interruptions actives là
        self.next_irq = 128                   # deux lignes après le retour de trame
        self.irq_pending = False
        self.apres_ei = False
        self.n_isr = 0
        self.firmware = False                 # True : le chargeur a le droit de l'appeler
        self.modes = [(0, 1)]                 # (instant, mode)
        self.gris = []                        # écritures du Gate Array avec une ROM active
        self.ga_encre, self.palette = 0, [0x54] * 17
        self.crtc_reg, self.crtc = 0, {}

    # --- interruptions du CPC ------------------------------------------------
    def _firmware(self, name):
        if not self.firmware:
            raise RuntimeError("firmware appelé après le démarrage : %s" % name)
        super()._firmware(name)
        self.m.iff1 = self.m.iff2 = 1         # LOW JUMP : interruptions actives

    def step(self):
        m = self.m
        pc = m.pc
        if m.iff1 and any(a <= pc < b for a, b in self.no_irq) \
                and not (self.mem[pc] == 0xC9 and self.mem[pc - 1] == 0xFB):   # (EI : RET de sortie)
            if not self.irq_on_in or self.irq_on_in[-1][1] != pc:
                self.irq_on_in.append((self.t, pc))
        if self.t >= self.next_irq:
            self.irq_pending = True
            self.next_irq += ((self.t - self.next_irq) // self.IRQ + 1) * self.IRQ
        if self.irq_pending and m.iff1 and not self.apres_ei:
            self.irq_pending = False
            self.n_isr += 1
            if self.firmware:                 # celles du firmware : durée estimée
                self.t += 150 if self.n_isr % 6 else 1000
            else:
                m.sp = (m.sp - 2) & 0xFFFF
                self.mem[m.sp], self.mem[m.sp + 1] = pc & 0xFF, pc >> 8
                m.iff1 = m.iff2 = 0
                m.pc = 0x0038
                self.t += 5
        self.apres_ei = self.mem[m.pc] == 0xFB
        super().step()

    def _out(self, port, value):
        super()._out(port, value)
        hi = (port >> 8) & 0xFF
        if hi == 0x7F:
            if value & 0xC0 == 0x00:
                self.ga_encre = 16 if value & 0x10 else value & 15
            elif value & 0xC0 == 0x40:
                self.palette[self.ga_encre] = value
            elif value & 0xC0 == 0x80:
                if value & 0x0C != 0x0C:
                    self.gris.append((self.t, value))
                self.modes.append((self.t, value & 3))
        elif hi == 0xBC:
            self.crtc_reg = value
        elif hi == 0xBD:
            self.crtc[self.crtc_reg] = value

    def _in(self, port):
        if (port >> 8) & 0xFF == 0xF4 and not self.ppi_a_input:
            return self.ppi_a                 # port A en sortie : relit le dernier octet écrit
        if (port >> 8) & 0xFF == 0xF5:
            v = 0x3E | (self.t % self.TRAME < self.VSYNC)
            for bit, line in self.lines.items():
                v |= (1 if line is None else line.level(self.t)) << bit
            return v
        if self.space_at is not None or self.key_events:
            keys = {k for a, b, k in self.key_events if a <= self.t < b}
            if self.space_at is not None and self.space_at <= self.t < self.space_at + self.space_len:
                keys.add(cpcsim.KEY_SPACE)
            self.keys = keys
        return super()._in(port)

    # --- l'écran, relu dans la mémoire vidéo -----------------------------------
    @property
    def mode(self):
        return self.modes[-1][1] if self.modes else 1

    @mode.setter
    def mode(self, _):
        pass

    def case(self, ligne, colonne):
        """Un caractère du mode 1 (à partir de 1) -> (caractère, encre, fond)."""
        base = 0xC000 + (ligne - 1) * 80 + (colonne - 1) * 2
        octets = b"".join(bytes(self.mem[base + 0x800 * k:base + 0x800 * k + 2]) for k in range(8))
        return CASES.get(octets, ("?", 0, 0))

    def grand(self, ligne, colonne):
        """Une lettre des titres (16 x 16 points, 2 x 2 cases) -> comme case."""
        trouve = [self.case_double(ligne, colonne, fond) for fond in (0, 1, 2)]
        return next((c for c in trouve if c), ("?", 0, 0))

    def case_double(self, ligne, colonne, fond):
        points, encres = [], set()
        for y in range(0, 16, 2):
            li = 0
            base = 0xC000 + (ligne - 1 + y // 8) * 80 + (colonne - 1) * 2 + 0x800 * (y % 8)
            octets = self.mem[base:base + 4]
            for x in range(8):                # un point sur deux, une ligne sur deux
                b, k = octets[x // 2], 3 - 2 * (x % 2)
                e = (b >> (4 + k)) & 1 | ((b >> k) & 1) << 1
                li = li << 1 | (e != fond)
                if e != fond:
                    encres.add(e)
            points.append(li)
        for code, dessin in POLICE.items():
            if bytes(points) == dessin and any(dessin) and len(encres) == 1:
                return caractere(code), encres.pop(), fond
        return None

    def row(self, n):
        return "".join(self.case(n, c)[0] for c in range(1, 41))

    def screen_text(self):
        return "\n".join(self.row(n) for n in range(1, 26))

    def row80(self, n):
        """Une ligne de texte du mode 2."""
        inverse = {v: caractere(k) for k, v in reversed(list(POLICE.items())) if k == 32 or any(v)}
        base = 0xC000 + (n - 1) * 80
        return "".join(inverse.get(bytes(self.mem[base + c + 0x800 * k] for k in range(8)), "?")
                       for c in range(80))

    # --- aides -------------------------------------------------------------------
    def var(self, name, n=1):
        v = self.peek(self.addr(name), n)
        return v[0] if n == 1 else int.from_bytes(v, "little")

    def to_menu(self):
        self.m.iff1 = self.m.iff2 = 1
        self.m.pc = self.addr("START")
        self.run_until("MENU_KEY")

    def taper(self, touche, duree=60_000):
        """Une touche enfoncée tout de suite, pendant duree µs."""
        self.key_events.append((self.t, self.t + duree, touche))

    def menu(self, key, until="MENU_KEY", limit=60_000_000):
        self.taper(CHIFFRES[key])
        self.run_until("ENTETE")
        self.run_until(until, limit)

    def run_to(self, t):
        """Jusqu'à cet instant (µs)."""
        while self.t < t:
            self.step()

    def start_test(self, key, son=0):
        """Depuis le menu jusqu'au récepteur du test 3 ou 4 (JOUER : sur ce son,
        comme s'il avait été choisi la fois d'avant)."""
        self.to_menu()
        self.poke(self.addr("INST"), [son])
        self.menu(key, until="RX_IDLE")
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
        cpc.call("POLICE_INIT")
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
        self.assertEqual(cpc.row(13).split(), [T("Verdict"), "OK", "OK"])
        self.assertEqual(cpc.row(15).strip(), "90 3C 64 80 3C 40")
        text = cpc.screen_text()
        self.assertIn("90 3C 64 NOTE ON  C 4  VEL 100 %s 1" % T("CANAL "), text)
        self.assertIn("80 3C 40 NOTE OFF C 4          %s 1" % T("CANAL "), text)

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
        cpc.call("POLICE_INIT")
        cpc.call("SHOW_RESULTS")
        self.assertEqual(cpc.row(13).split()[2], T("   RIEN").strip())
        self.assertIn(T("aucun octet décodé"), cpc.screen_text())

    def test_trace_draws(self):
        cpc = self.capture({6: stream([0x90, 0x3C, 0x64], 5), 7: None})
        cpc.key_events = [(cpc.t + 2_000_000, cpc.t + 2_100_000, cpcsim.KEY_SPACE)]
        cpc.call("TRACE")
        self.assertEqual(cpc.mode, 2)
        self.assertEqual(cpc.row80(1).strip(), T("TRACE    haut : CASSETTE    bas : BUSY    un bit MIDI = 4 points (32 us)"))
        # bande 1 : BUSY sur les lignes de texte 5 (haut) et 6 (bas), pixels 2-3
        hi = cpc.peek(0xC000 + 5 * 80 + 0x1000, 80)
        lo = cpc.peek(0xC000 + 6 * 80 + 0x1000, 80)
        self.assertTrue(any(hi) and any(lo))
        self.assertEqual(hi[60:], bytes([0xFF] * 20))   # repos ensuite


class Ecran(unittest.TestCase):
    """L'affichage maison : couleurs, bandeau, modes, plus de firmware."""

    def test_menu(self):
        """L'image du site en haut (mode 0), le menu dessous (mode 1)."""
        cpc = MidiCPC()
        cpc.to_menu()
        cpc.run_to(cpc.t + 100_000)
        lignes = gen_screen.bandeau()
        for y, ligne in enumerate(lignes):
            base = 0xC000 + gen_screen.screen_address(y, 0)
            attendu = bytes(gen_screen.pack_pair(ligne[2 * x], ligne[2 * x + 1]) for x in range(80))
            self.assertEqual(cpc.peek(base, 80), attendu, "ligne %d du bandeau" % y)
        self.assertEqual(cpc.row(13).strip(), VERSION)
        for n, touche, nom, texte in ((15, "1", " SONDE", "niveaux et fronts"),
                                      (17, "2", " CAPTURE", "octets, tracé du signal"),
                                      (19, "3", " RECEPTION", "messages en direct"),
                                      (21, "4", " JOUER", "24 sons chiptune"),
                                      (23, "E", " ENTREE", "BUSY, imprimante 11   ")):
            self.assertEqual(cpc.row(n).strip(), "%s %-11s%s" % (touche, T(nom), T(texte).strip()))
        self.assertEqual(cpc.case(15, 3), ("1", 0, 2))              # marine sur cyan
        self.assertEqual(cpc.case(15, 6), (T(" SONDE")[1], JAUNE, 0))
        # les encres du bandeau (0 à 12 : fixes) et les deux modes de chaque trame
        self.assertEqual(cpc.palette[:13], [COULEURS[c] for c in gen_screen.ENCRES_MENU[:13]])
        self.assertEqual(cpc.palette[16], COULEURS[1])              # la bordure : marine
        t0 = cpc.t
        cpc.run_to(t0 + 10 * cpc.TRAME)
        ecran = [(t % cpc.TRAME, m) for t, m in cpc.modes if t > t0]
        self.assertEqual([m for _, m in ecran], [0, 1] * 10 if ecran[0][1] == 0 else [1, 0] * 10)
        haut = 72 * 64                          # première ligne affichée, 64 µs par ligne
        for t, m in ecran:
            if m == 0:
                self.assertLess(t, haut)
            else:                                                   # sous le bandeau, avant le texte
                self.assertGreaterEqual(t, haut + gen_screen.HAUT_BANDEAU * 64)
                self.assertLess(t, haut + 12 * 8 * 64)
        self.assertEqual(cpc.gris, [], "une ROM est restée active")
        self.assertEqual((cpc.crtc.get(12), cpc.crtc.get(13)), (0x30, 0))

    def test_do_mi_sol(self):
        """Les touches do, mi et sol du bandeau s'allument à leur tour."""
        cpc = MidiCPC()
        cpc.to_menu()
        vus = set()
        for _ in range(8):
            cpc.run_to(cpc.t + 25 * cpc.TRAME)
            vus.add(tuple(cpc.palette[13:16]))
        self.assertGreaterEqual(len(vus), 4)

    def test_ecran_des_essais(self):
        """Hors du menu : mode 1, plus d'interruptions, marine, jaune, cyan, blanc."""
        for touche, titre in (("1", T(" SONDE")[1:]), ("3", T(" RECEPTION")[1:]), ("4", T(" JOUER")[1:])):
            cpc = MidiCPC()
            cpc.to_menu()
            cpc.menu(touche, until="TS_LOOP" if touche == "1" else "RX_IDLE")
            self.assertEqual(cpc.mode, 1)
            self.assertEqual(cpc.palette[:4] + cpc.palette[16:],
                             [COULEURS[c] for c in (1, 24, 20, 26, 1)])
            self.assertTrue(cpc.row(1).startswith("CPC-MIDI"), cpc.row(1))
            self.assertEqual(cpc.grand(3, 1), (touche, 0, JAUNE))
            self.assertEqual("".join(cpc.grand(3, 5 + 2 * i)[0] for i in range(len(titre))), titre)
            self.assertEqual(cpc.gris, [])


class FromMenu(unittest.TestCase):
    def start(self):
        cpc = MidiCPC()
        cpc.to_menu()
        self.assertIn(VERSION, cpc.row(13))
        return cpc

    def test_sonde(self):
        cpc = self.start()
        cpc.menu("1", until="TS_LOOP")
        cpc.lines[6] = Line(stream([0x90, 0x3C, 0x64] * 120, cpc.t + 1000, gap_us=2000))
        for _ in range(4):
            cpc.step()
            cpc.run_until("TS_LOOP")
        # la dernière fenêtre affichée a vu des fronts sur BUSY, aucun sur cassette
        self.assertRegex(cpc.row(7), "%s +1  %s +0   Total +0 " % (T("Niveau"), T("Fronts")))
        fronts = int(re.search(r"%s +1  %s +(\d+)" % (T("Niveau"), T("Fronts")), cpc.row(12))[1])
        self.assertGreater(fronts, 100)
        self.assertGreater(cpc.row(13).count("■"), 15)
        self.assertEqual(cpc.row(8).count("■"), 0)
        cpc.taper(cpcsim.KEY_SPACE, 500_000)            # SONDE lit le clavier toutes les 0,15 s
        cpc.run_until("MENU_KEY")
        self.assertIn(VERSION, cpc.row(13))

    def test_autre_entree(self):
        """E : cassette au lieu de BUSY."""
        cpc = self.start()
        self.assertIn(T("BUSY, imprimante 11   "), cpc.row(23))   # entrée par défaut
        cpc.taper(KEY_E)
        cpc.step()
        cpc.run_until("MENU_KEY")
        self.assertIn(T("CASSETTE, prise TAPE 4"), cpc.row(23))
        self.assertEqual(cpc.var("INP_MASK"), 0x80)
        cpc.menu("3", until="RX_IDLE")
        self.assertIn(T("TAPE repos ") + "1", cpc.row(25))
        cpc.lines[7] = Line(stream([0x90, 0x3C, 0x64], cpc.t + 5000))
        cpc.run_to(cpc.t + 20_000)
        self.assertEqual(cpc.var("RX_COUNT", 2), 3)

    def test_reception(self):
        cpc = self.start()
        cpc.menu("3", until="RX_IDLE")
        t0 = cpc.t
        data = [0xFE] + [0x90, 0x3C, 0x64] + [0xB0, 0x01, 0x20] + [0xE0, 0x00, 0x40] + \
               [0xC0, 0x05] + [0x80, 0x3C, 0x40]
        ev = []
        for i, chunk in enumerate([data[0:1], data[1:4], data[4:7], data[7:10], data[10:12],
                                   data[12:15]]):
            ev += stream(chunk, t0 + 2000 + i * 57_000)     # (entre deux appels du récepteur)
        cpc.lines[6] = Line(ev)
        cpc.space_at = t0 + 420_000
        cpc.run_until("MENU_KEY", 60_000_000)
        # le menu a été réaffiché : on regarde ce que RECEPTION a noté
        self.assertEqual(cpc.var("RX_COUNT", 2), 15)
        self.assertEqual(cpc.var("RX_ERRS", 2), 0)
        self.assertEqual(cpc.var("CNT_FE", 2), 1)

    def test_reception_screen(self):
        cpc = self.start()
        cpc.menu("3", until="RX_IDLE")
        t0 = cpc.t
        cpc.lines[6] = Line(stream([0x90, 0x3C, 0x64], t0 + 2000) +
                            stream([0xB0, 0x01, 0x20], t0 + 80_000))
        cpc.run_to(t0 + 1_600_000)                      # affichage après 1 s de silence
        self.assertEqual(cpc.row(6), "90 3C 64 NOTE ON  C 4  VEL 100 %s 1 " % T("CANAL "))
        self.assertEqual(cpc.row(7), "B0 01 20 %s  1 =  32    %s 1←" % (T("CONTROLE "), T("CANAL ")))
        self.assertEqual(cpc.row(24), "%-7s    6 %-8s    0 %-7s    0 " % (T("Octets"), T("Erreurs"), T("Sautes")))
        self.assertEqual(cpc.row(25), ("F8         0 FE          0 %s1" % T("BUSY repos ")).ljust(40))
        cpc.taper(cpcsim.KEY_SPACE)
        cpc.run_until("MENU_KEY")

    def test_jouer(self):
        cpc = self.start()
        cpc.menu("4", until="RX_IDLE")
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
        self.assertEqual(w[:3], [(0, p60 & 255), (1, p60 >> 8), (8, 100 >> 3)])     # Carré
        self.assertEqual(w[3:6], [(0, p62 & 255), (1, p62 >> 8), (8, 15)])
        self.assertEqual(w[6], (8, 0))                  # 62 relâchée (une écriture, comme la v1)
        self.assertEqual(w[7:], [(8, 0), (9, 0), (10, 0), (7, 0x3F)])    # silence en sortant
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
        cpc.run_to(t0 + 3_500_000)
        self.assertEqual((cpc.var("RX_COUNT", 2), cpc.var("RX_ERRS", 2)), (PLAYING_BYTES, 0))
        text = cpc.screen_text()
        self.assertEqual(text.count("NOTE ON"), 6, text)
        self.assertEqual(text.count("NOTE OFF"), 6, text)

    def test_reception_replay_during_display(self):
        """Le clavier rejoue pendant l'affichage : l'affichage s'arrête,
        au plus les deux premiers messages de la reprise (5 octets) sont
        perdus (passés en entier, jamais lus à moitié) ; le menu se réaffiche
        ensuite correctement."""
        cpc = MidiCPC()
        t0 = cpc.start_test("3")
        first = playing(t0 + 2000)
        cpc.lines[6] = Line(first)
        cpc.run_until("SHOW_LOG", 200_000_000)          # l'affichage commence...
        debut = cpc.t
        again = playing(debut + 20_000)                 # ... on rejoue 20 ms après
        cpc.lines[6] = Line(first + again)
        cpc.space_at = debut + 3_000_000
        cpc.run_until("MENU_KEY", 300_000_000)
        got = cpc.var("RX_COUNT", 2)
        self.assertGreaterEqual(got, 2 * PLAYING_BYTES - 5, (got, cpc.var("RX_ERRS", 2)))
        self.assertEqual(cpc.var("RX_ERRS", 2), 0)
        self.assertIn(VERSION, cpc.row(13))             # (abort remis à 0)
        self.assertIn("4 " + T(" JOUER"), cpc.row(21))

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
    """Le récepteur compte les microsecondes : aucune interruption pendant les
    essais 3 et 4, même pendant l'affichage.  (En v1.1, le firmware les
    réactivait à chaque affichage : erreurs après la première pause, puis
    retour tout seul au menu.)"""

    def session(self, key, pauses, clock=False, returns=()):
        cpc = MidiCPC()
        t0 = cpc.start_test(key)
        n_isr = cpc.n_isr
        ev, t = [], t0 + 2000
        for pause in pauses:                  # jeu, pause (affichage), jeu...
            ev += playing(t)
            t += 700_000 + pause
        end = t + 1_500_000
        cpc.lines[6] = Line(with_clock(ev, t0 + 500, end) if clock else ev)
        cpc.key_events = [(t0 + r, t0 + r + 120_000, cpcsim.KEY_RETURN) for r in returns]
        cpc.space_at = end
        cpc.run_to(end)
        self.assertEqual(cpc.n_isr, n_isr, "interruption pendant l'essai")
        self.assertRegex(cpc.row(24), T("Octets") + " +[1-9]", "(aucun affichage : test sans objet)")
        cpc.run_until("MENU_KEY", 2_000_000_000)
        return cpc, t0, end

    def check(self, cpc, end, n_bytes):
        self.assertGreaterEqual(cpc.t, end, "le test a quitté tout seul")
        self.assertEqual(cpc.irq_on_in, [], "interruptions actives dans le récepteur")
        self.assertEqual(cpc.var("RX_ERRS", 2), 0)
        # un message qui commence pendant un traitement passe en entier
        # (Sautes) : au plus un message de note dans la séance, et une ou deux
        # horloges
        got, sautes = cpc.var("RX_COUNT", 2) - cpc.var("CNT_F8", 2), cpc.var("RX_SKIPS", 2)
        self.assertGreaterEqual(got, n_bytes - 3, (got, sautes))
        self.assertLessEqual(sautes, 3 if cpc.var("CNT_F8", 2) else 1)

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
    """Jeu aléatoire avec horloge (le cas du clavier réel) ou time code, le
    module branché directement sur le CPC.

    Limite connue du récepteur de la v1 : un message qui commence pendant un
    traitement (0,1 à 1 ms après chaque message, horloge, time code) est
    perdu.  La v1 le lisait alors à partir de son milieu : faux statut, et
    sans time code (qui fait renvoyer le statut toutes les 10 ms) toutes les
    notes suivantes étaient perdues ou fausses.  Depuis la v1.1 il passe en
    entier : jamais de note fausse.  Le Pro Micro supprime cette limite
    (tools/test_promicro.py)."""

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


# Les 24 sons : mélangeur, forme d'enveloppe fixe, demi-tons au-dessus de la
# note pour A, B, C au départ (None : voix muette ou calculée autrement)
SONS = [("Carré", 0x3E, None, (0,)), ("Octave", 0x3C, None, (0, 12)), ("Chorus", 0x3C, None, (0,)),
        ("Buzzer", 0x3F, 8, ()), ("Triangle", 0x3F, 10, ()), ("Sync", 0x3E, 12, (0,)),
        ("Pincé", 0x3E, None, (0,)), ("Bruit", 0x37, None, ()), ("Vibrato", 0x3E, None, (0,)),
        ("Écho", 0x38, None, (0,)), ("Basse", 0x3E, 12, (0,)), ("Orgue", 0x38, None, (0, 12, 19)),
        ("Cordes", 0x38, None, (0,)), ("Cloche", 0x38, None, (0, 17, 29)),
        ("Quinte", 0x38, None, (0, 7, 12)), ("Majeur", 0x38, None, (0, 4, 7)),
        ("Mineur", 0x38, None, (0, 3, 7)), ("Arpège", 0x3E, None, (0,)),
        ("Arp. min.", 0x3E, None, (0,)), ("Arp. oct.", 0x3E, None, (0,)),
        ("Laser", 0x3E, None, ()), ("Pièce", 0x3E, None, (0,)), ("Sirène", 0x3E, None, (0,)),
        ("Batterie", 0x3E, None, ())]
SANS_MOLETTE = ("Bruit", "Laser", "Batterie")


class Sons(unittest.TestCase):
    """JOUER : 24 sons, une note à la fois, flèches, programme, molette."""

    def start(self, son=0):
        """JOUER sur ce son ; -> machine, instant, écritures de l'AY déjà faites."""
        cpc = MidiCPC()
        t0 = cpc.start_test("4", son)
        return cpc, t0, len(cpc.ay_writes)

    def run_jouer(self, cpc, events, until):
        cpc.lines[6] = Line(reveille(events))
        cpc.run_to(until)

    def voix(self, cpc):
        return tuple(cpc.ay[2 * v] | cpc.ay[2 * v + 1] << 8 for v in range(3))

    def test_table(self):
        """Les 24 sons de la table : nom affiché, mélangeur, enveloppe."""
        cpc = MidiCPC()
        cpc.start_test("4")
        for n, (nom, mix, forme, _) in enumerate(SONS):
            lu = "".join(cpc.case(6 + n % 8, 1 + 13 * (n // 8) + i)[0] for i in range(12))
            self.assertEqual(lu.strip(), "%d%s" % (n + 1, T(" " + nom)))
            avant = len(cpc.ay_writes)
            cpc.call("INST_SELECT", a=n)
            w = [(r, v) for _, r, v in cpc.ay_writes[avant:]]
            self.assertEqual(w[:4], [(8, 0), (9, 0), (10, 0), (7, mix)], nom)
            self.assertEqual([v for r, v in w if r == 13], [] if forme is None else [forme], nom)

    def test_notes_de_depart(self):
        """Hauteur de chaque voix et volume, pour une note grave et une aiguë."""
        for n, (nom, mix, forme, ecarts) in enumerate(SONS):
            for note in (40, 69):
                cpc, t0, w0 = self.start(n)
                self.run_jouer(cpc, stream([0x90, note, 100], t0 + 1000), t0 + 8_000)
                for v, d in enumerate(ecarts):
                    self.assertEqual(self.voix(cpc)[v], period(note + d), (nom, note, v))
                p = period(note)
                if nom in ("Buzzer", "Sync", "Triangle", "Basse"):
                    env = {"Triangle": 32, "Basse": 8}.get(nom, 16)
                    self.assertEqual(cpc.ay[11] | cpc.ay[12] << 8, int(p / env + 0.5), nom)
                if nom in ("Buzzer", "Sync", "Triangle", "Basse", "Pincé", "Bruit"):
                    self.assertEqual(cpc.ay[8], 0x10, nom)          # suit l'enveloppe
                elif nom == "Cordes":
                    self.assertLess(cpc.ay[8], 12)                  # monte doucement
                else:
                    self.assertEqual(cpc.ay[8], 12, nom)
                if nom in ("Chorus", "Cordes"):                     # désaccordées
                    for autre in self.voix(cpc)[1:2 if nom == "Chorus" else 3]:
                        cents = abs(1200 * math.log2(autre / p))
                        self.assertTrue(5 < cents < 35, (nom, note, cents))

    def test_silence_apres_le_relachement(self):
        """Tous les sons finissent par se taire, seuls ou au Note Off."""
        for n, (nom, _, forme, _) in enumerate(SONS):
            cpc, t0, _ = self.start(n)
            self.run_jouer(cpc, stream([0x90, 60, 100], t0 + 1000) + stream([60, 0], t0 + 200_000),
                           t0 + 230_000)
            if nom in ("Cordes", "Cloche", "Écho"):
                self.assertTrue(any(cpc.ay[8:11]), nom)             # résonne encore
            if nom in ("Cordes", "Cloche", "Écho", "Laser", "Batterie"):
                cpc.run_to(t0 + 1_900_000)
            if cpc.ay[8] == 0x10:                                   # \\___ : l'enveloppe s'éteint
                self.assertIn(nom, ("Pincé", "Bruit", "Pièce"))
                self.assertEqual(cpc.ay[13], 0)
                self.assertEqual(cpc.ay[9:11], [0, 0])
            else:
                self.assertEqual(cpc.ay[8:11], [0, 0, 0], nom)

    def test_one_voice_no_return(self):
        """Une note à la fois : chacune remplace la précédente, rien ne « reprend »."""
        cpc, t0, w0 = self.start()
        ev = (stream([0x90, 60, 100], t0 + 2000) + stream([62, 100], t0 + 100_000) +
              stream([62, 0], t0 + 200_000) + stream([60, 0], t0 + 300_000))
        self.run_jouer(cpc, ev, t0 + 600_000)
        tones = [v for _, r, v in cpc.ay_writes[w0:] if r == 0]
        self.assertEqual(tones, [period(60) & 255, period(62) & 255])
        vols = [v for _, r, v in cpc.ay_writes[w0:] if r == 8]
        self.assertEqual(vols, [12, 12, 0])             # 62 relâchée : silence ; 60 : rien

    def test_program_change(self):
        """Programme 4 : Buzzer, à l'écran aussi (nom sur fond jaune, description)."""
        cpc, t0, w0 = self.start()
        ev = stream([0xC0, 3], t0 + 2000) + stream([0x90, 48, 100], t0 + 50_000)
        self.run_jouer(cpc, ev, t0 + 700_000)
        self.assertEqual(cpc.var("INST"), 3)
        self.assertEqual(cpc.case(9, 4), ("B", 0, JAUNE))
        self.assertEqual(cpc.case(6, 4), (T(" Carré")[1], BLANC, 0))
        self.assertEqual(cpc.row(15).strip(), T("Enveloppe en dents de scie, pour basses"))
        ep = int(period(48) / 16 + 0.5)
        w = [(r, v) for _, r, v in cpc.ay_writes[w0:]]
        i = w.index((13, 0x08))                         # dents de scie
        self.assertEqual(w[i + 1:i + 4], [(11, ep & 255), (12, ep >> 8), (8, 0x10)])

    def test_program_change_past_24(self):
        cpc, t0, w0 = self.start()
        self.run_jouer(cpc, stream([0xC0, 24 + 24 + 5], t0 + 2000), t0 + 20_000)
        self.assertEqual(cpc.var("INST"), 5)

    def test_fleches(self):
        """Haut, bas : un son ; gauche, droite : une colonne ; on fait le tour."""
        for touches, son in (((cpcsim.KEY_DOWN,), 1), ((cpcsim.KEY_UP,), 23),
                             ((cpcsim.KEY_RIGHT,), 8), ((cpcsim.KEY_LEFT,), 16),
                             ((cpcsim.KEY_RIGHT, cpcsim.KEY_RIGHT, cpcsim.KEY_UP), 15)):
            cpc, t0, w0 = self.start()
            cpc.key_events = [(t0 + 50_000 + i * 500_000, t0 + 300_000 + i * 500_000, k)
                              for i, k in enumerate(touches)]
            cpc.run_to(t0 + 500_000 * len(touches) + 300_000)
            self.assertEqual(cpc.var("INST"), son, touches)
            self.assertEqual(cpc.case(6 + son % 8, 1 + 13 * (son // 8) + 3)[1:], (0, JAUNE))

    def test_appuis_brefs(self):
        """Huit petits coups de 40 ms sur la flèche du bas : huit sons plus
        loin, au repos comme pendant une note tenue derrière le Pro Micro."""
        for note in (False, True):
            cpc, t0, w0 = self.start()
            if note:
                cpc.lines[6] = Line(stream([0x80], t0 + 1000) + stream([0x90, 60, 100], t0 + 4000))
            cpc.key_events = [(t0 + 60_000 + i * 90_000, t0 + 100_000 + i * 90_000, cpcsim.KEY_DOWN)
                              for i in range(8)]
            cpc.run_to(t0 + 900_000)
            self.assertEqual(cpc.var("INST"), 8, note)

    def test_pince_rings_after_release(self):
        cpc, t0, w0 = self.start(6)
        ev = stream([0x90, 60, 100], t0 + 2000) + stream([60, 0], t0 + 100_000)
        self.run_jouer(cpc, ev, t0 + 400_000)
        w = [(r, v) for t, r, v in cpc.ay_writes[w0:]]
        self.assertEqual(w, [(0, period(60) & 255), (1, period(60) >> 8), (13, 0), (8, 0x10)])

    def test_arpege(self):
        """do mi sol do, puis on recommence ; 45 notes par seconde."""
        cpc, t0, w0 = self.start(17)
        self.run_jouer(cpc, stream([0x90, 60, 100], t0 + 2000), t0 + 400_000)
        w = [(t, v) for t, r, v in cpc.ay_writes[w0:] if r == 0]
        self.assertEqual([v for _, v in w[:9]],
                         [period(60 + d) & 255 for d in (0, 4, 7, 12, 0, 4, 7, 12, 0)])
        pas = [b[0] - a[0] for a, b in zip(w[1:], w[2:])]
        self.assertTrue(all(20_000 < x < 25_000 for x in pas), pas)

    def test_batterie(self):
        """Une percussion par touche, la même à toutes les octaves."""
        vus = []
        for note in range(36, 48):
            cpc, t0, w0 = self.start(23)
            self.run_jouer(cpc, stream([0x90, note, 127], t0 + 2000), t0 + 9_000)
            vus.append((cpc.ay[7], cpc.ay[6], cpc.ay[0] | cpc.ay[1] << 8, cpc.var("BT_FIN")))
        self.assertEqual(len(set(vus)), 12)
        cpc, t0, w0 = self.start(23)
        self.run_jouer(cpc, stream([0x90, 74, 127], t0 + 2000), t0 + 9_000)
        self.assertEqual((cpc.ay[7], cpc.ay[6], cpc.ay[0] | cpc.ay[1] << 8, cpc.var("BT_FIN")), vus[2])

    def test_return_shows_with_clock(self):
        """Horloge permanente (module en direct) : rien ne s'affiche seul ;
        RETURN affiche tout."""
        cpc, t0, w0 = self.start()
        cpc.lines[6] = Line(with_clock(playing(t0 + 2000), t0 + 500, t0 + 2_600_000))
        cpc.key_events = [(t0 + 1_500_000, t0 + 1_650_000, cpcsim.KEY_RETURN)]
        cpc.run_to(t0 + 1_490_000)
        self.assertEqual(cpc.row(16)[5:12].strip(), "")
        cpc.run_to(t0 + 2_600_000)
        vols = [v for _, r, v in cpc.ay_writes[w0:] if r == 8]
        self.assertEqual(vols, PLAYING_VOLUMES)
        self.assertEqual(cpc.var("RX_ERRS", 2), 0)
        self.assertEqual(cpc.row(16)[:12], T("Note") + " F 4 110")
        self.assertRegex(cpc.row(25), "F8 +[1-9]")

    def test_enter_shows_reception_with_clock(self):
        cpc = MidiCPC()
        t0 = cpc.start_test("3")
        cpc.lines[6] = Line(with_clock(playing(t0 + 2000), t0 + 500, t0 + 3_000_000))
        cpc.key_events = [(t0 + 1_500_000, t0 + 1_650_000, KEY_ENTER)]
        cpc.run_to(t0 + 3_000_000)
        text = cpc.screen_text()
        self.assertEqual(cpc.var("RX_ERRS", 2), 0)
        self.assertEqual((text.count("NOTE ON"), text.count("NOTE OFF")), (6, 6), text)

    def test_tout_s_arrete(self):
        """Contrôleurs 120 à 127 (All Sound Off, All Notes Off...)."""
        for n in (0, 12, 13):
            cpc, t0, w0 = self.start(n)
            ev = stream([0x90, 60, 100], t0 + 2000) + stream([0xB0, 123, 0], t0 + 150_000)
            self.run_jouer(cpc, ev, t0 + 170_000)
            self.assertEqual(cpc.ay[8:11], [0, 0, 0], SONS[n][0])
            self.assertEqual(cpc.peek(cpc.addr("TENUES"), 16), bytes(16))


class Molette(unittest.TestCase):
    """La molette de hauteur : +-2 demi-tons, sans relancer la note."""

    def regler(self, cpc, v):
        """Message E0 (v : 0 à 16383, repos 8192)."""
        cpc.poke(cpc.addr("MP_D1"), [v & 127])
        cpc.poke(cpc.addr("MP_D2"), [v >> 7])
        cpc.call("MOLETTE")

    def test_periodes(self):
        """per_note : entre deux demi-tons, en ligne droite, au plus proche."""
        cpc = MidiCPC()
        table = [period(n) for n in range(-2, 131)]
        for v, notes in [(v, range(0, 128, 5)) for v in range(0, 16384, 777)] + \
                        [(v, range(128)) for v in (0, 4096, 8192, 8193, 12288, 16383)]:
            self.regler(cpc, v)
            pos = max(-64, min(64, (v + 64 >> 7) - 64)) / 32        # demi-tons
            for note in notes:
                cpc.call("PER_NOTE", a=note)
                bas = math.floor(pos)
                p0, p1 = table[note + bas + 2], table[note + bas + 3]
                attendu = p0 - (p0 - p1) * (pos - bas)
                self.assertTrue(attendu - 0.01 <= cpc.m.hl < attendu + 1, (v, note, cpc.m.hl, attendu))

    def test_au_repos(self):
        cpc = MidiCPC()
        self.regler(cpc, 8192)
        for note in range(128):
            cpc.call("PER_NOTE", a=note)
            self.assertEqual(cpc.m.hl, period(note))

    def jouer(self, son, note, positions, depuis=0):
        """Une note tenue, puis la molette, toutes les 6 ms (moins que le
        silence qui réveille le programme).
        -> machine, écritures dans l'AY à partir de tant de µs après le
        premier message de molette"""
        cpc = MidiCPC()
        t0 = cpc.start_test("4", son)
        ev = stream([0x90, note, 100], t0 + 20_000)
        ev += [e for i, v in enumerate(positions)
               for e in stream([0xE0, v & 127, v >> 7], t0 + 100_000 + 6_000 * i)]
        cpc.lines[6] = Line(reveille(ev))
        cpc.run_to(t0 + 100_000 + 3 * 320 + depuis)
        w0 = len(cpc.ay_writes)
        cpc.run_to(t0 + 100_000 + 6_000 * len(positions) + 80_000)
        return cpc, [(r, v) for _, r, v in cpc.ay_writes[w0:]]

    def test_tous_les_sons(self):
        """En haut : deux demi-tons de plus sur toutes les voix, sans relancer
        la note (ni enveloppe, ni volume) ; les bruits n'y sont pas sensibles."""
        for n, (nom, _, _, ecarts) in enumerate(SONS):
            if nom in ("Vibrato", "Écho", "Arpège", "Arp. min.", "Arp. oct.", "Sirène", "Pièce"):
                continue                                            # bougent seuls : voir plus bas
            cpc, w = self.jouer(n, 55, (12000, 16383))
            voix = tuple(cpc.ay[2 * v] | cpc.ay[2 * v + 1] << 8 for v in range(3))
            if nom in SANS_MOLETTE:
                self.assertEqual(cpc.var("PB_SALE"), 0, nom)
                continue
            for v, d in enumerate(ecarts):
                self.assertEqual(voix[v], period(57 + d), (nom, v))
            self.assertFalse([r for r, _ in w if r == 13], nom)     # enveloppe pas relancée
            if nom not in ("Cordes", "Cloche"):
                self.assertFalse([r for r, _ in w if r >= 8 and r not in (11, 12)], nom)
            if nom in ("Buzzer", "Sync", "Triangle", "Basse"):
                env = {"Triangle": 32, "Basse": 8}.get(nom, 16)
                self.assertEqual(cpc.ay[11] | cpc.ay[12] << 8, int(period(57) / env + 0.5), nom)

    def test_sons_qui_bougent(self):
        for nom in ("Vibrato", "Écho", "Arpège", "Arp. min.", "Arp. oct.", "Sirène", "Pièce"):
            n = [s[0] for s in SONS].index(nom)
            hauts = []
            for v in (8192, 16383):                                 # au repos, puis en haut
                cpc, w = self.jouer(n, 31, (v,) * 12, depuis=25_000)
                hauts.append(set(x | y << 8 for (r, x), (q, y) in zip(w, w[1:]) if (r, q) == (0, 1)))
            rapport = max(hauts[0]) / max(hauts[1]) if hauts[0] else period(31) / max(hauts[1])
            self.assertAlmostEqual(1200 * math.log2(rapport), 200, delta=12, msg=nom)

    def test_echo_suit(self):
        """Les deux échos suivent la molette aussi."""
        cpc, _ = self.jouer(9, 55, (16383,) * 50)
        voix = tuple(cpc.ay[2 * v] | cpc.ay[2 * v + 1] << 8 for v in range(3))
        self.assertEqual(voix, (period(57),) * 3)

    def test_la_note_suivante_la_garde(self):
        """Molette tenue : les notes suivantes sont décalées aussi ; au repos,
        elles redeviennent justes ; un changement de son n'y touche pas."""
        cpc = MidiCPC()
        t0 = cpc.start_test("4")
        S = stream
        cpc.lines[6] = Line(reveille(
            S([0xE0, 0, 0], t0 + 1000) + S([0x90, 60, 100], t0 + 50_000) +
            S([0xC0, 1], t0 + 100_000) + S([0x90, 62, 100], t0 + 150_000) +
            S([0xE0, 0, 64], t0 + 200_000)))
        for ms, note in ((60, 58), (160, 60), (220, 62)):
            cpc.run_to(t0 + ms * 1000)
            self.assertEqual(cpc.ay[0] | cpc.ay[1] << 8, period(note), ms)
        cpc.lines[6] = Line(reveille(S([0xE0, 0, 127], t0 + 230_000) +
                                     S([0xB0, 121, 0], t0 + 260_000)))
        cpc.run_to(t0 + 250_000)
        self.assertNotEqual(cpc.var("PB_COL"), 6)
        cpc.run_to(t0 + 280_000)                                    # Reset All Controllers
        self.assertEqual((cpc.var("PB_COL"), cpc.var("PB_F")), (6, 0))
        self.assertEqual(cpc.var("PB_ADR", 2), cpc.addr("PERIODS"))

    def test_repere_a_l_ecran(self):
        """Derrière le Pro Micro (reconnu à un octet 80 seul), le curseur suit."""
        cpc = MidiCPC()
        t0 = cpc.start_test("4")
        self.assertEqual(cpc.row(16)[18:], "%-8s──────■────── " % T("Molette"))
        cpc.lines[6] = Line(reveille(stream([0xE0, 127, 127], t0 + 4000)))
        cpc.run_to(t0 + 200_000)
        self.assertEqual(cpc.row(16)[18:], "%-8s────────────■ " % T("Molette"))
        self.assertEqual((cpc.case(16, 39)[1], cpc.case(16, 33)[1]), (JAUNE, CYAN))
        cpc.lines[6] = Line(reveille(stream([0xE0, 0, 0], t0 + 210_000)))
        cpc.run_to(t0 + 400_000)
        self.assertEqual(cpc.row(16)[18:], "%-8s■──────────── " % T("Molette"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
