"""Plus longs intervalles entre deux lectures de la ligne MIDI pendant le jeu.

Un bit de start dure 32 µs : partout où le programme travaille en recevant
(hors firmware, suivi de 0,4 ms de repos vérifié), deux lectures de la
ligne ne doivent pas être plus espacées, sinon un octet peut commencer sans
être vu.  Ce script fait jouer un clavier simulé (jeu rapide, horloge et
time code) dans JOUER puis RECEPTION et liste les plus longs intervalles,
avec le CHK (dans l'ordre du source) ou la routine de chaque extrémité.

    python tools/gaps_miditest.py          (après build.sh ; pip install z80)
"""
import bisect
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_miditest as T  # noqa: E402


class Gap(T.MidiCPC):
    def __init__(self):
        super().__init__()
        self.reads, self.fw_times, self.track = [], [], False

    def _in(self, port):
        if self.track and (port >> 8) & 0xFF == 0xF5:
            self.reads.append((self.t, self.m.pc))
        return super()._in(port)

    def _firmware(self, name):
        if self.track:
            self.fw_times.append(self.t)
        return super()._firmware(name)


def chk_lines():
    """N° de CHK -> 'routine:ligne' dans src/miditest.asm."""
    out, n, lab, inmac = {}, 0, "", False
    src = open(os.path.join(HERE, "..", "src", "miditest.asm"), encoding="utf-8").read()
    for i, line in enumerate(src.split("\n"), 1):
        if re.match(r"\s+macro \w+", line):
            inmac = True
            continue
        if inmac:
            inmac = "mend" not in line
            continue
        m = re.match(r"^([A-Za-z_]\w*):", line)
        if m:
            lab = m.group(1)
        if re.match(r"^(\w+:)?\s+(POLL|LSTART|LPAIRM|LPAIRI|LEND)\b", line):
            out[n] = "%s:%d" % (lab, i)
            n += 1
    return out


def measure(key, label, inst=None, top=15):
    events, _, end = T.keyboard(2, 2, gap_ms=25, clock=True, mtc=True)
    if inst is not None:                   # changement de programme d'abord
        events = [(t + 2000, b) for t, b in events]
        events = sorted(events + [(100, 0xC0), (420, inst)])
    cpc = Gap()
    cpc.to_menu()
    cpc.chars = [ord(key)]
    cpc.step()
    cpc.run_until("RX_IDLE")
    t0 = cpc.t
    cpc.lines[6] = T.Line([(t0 + 5000 + t, b) for t, b in events])
    cpc.space_at = t0 + 5000 + end + 1_500_000
    cpc.track = True
    cpc.run_until("MENU_KEY", 2_000_000_000)
    inv = {v: k for k, v in cpc.sym.items()}
    addrs = sorted(inv)
    lines = chk_lines()

    def where(pc):
        name = inv[addrs[bisect.bisect_right(addrs, pc) - 1]]
        if name.startswith("CHK_SITE"):
            return "POLL %s" % lines.get(int(name[8:]), "?")
        return name

    gaps = []
    for (t1, p1), (t2, p2) in zip(cpc.reads, cpc.reads[1:]):
        if t2 > cpc.space_at:
            break
        i = bisect.bisect_right(cpc.fw_times, t1)
        if i < len(cpc.fw_times) and cpc.fw_times[i] < t2:
            continue                       # firmware : suivi d'un instant sûr
        a, b = where(p1), where(p2)
        # Seules comptent les lectures qui peuvent décoder un octet : un POLL,
        # la 1re lecture du traitement, la reprise dans le récepteur.  (Les
        # autres sont dans un passage sourd suivi de 0,36 ms de repos vérifié,
        # ou dans la lecture d'un octet.)
        if not (b.startswith("POLL") or b in ("HANDLER", "RX_CALL")):
            continue
        gaps.append((t2 - t1, a, b))
    gaps.sort(reverse=True)
    normal = max([g[0] for g in gaps if g[1] != "RIN_OUT"] or [0])
    after = max([g[0] for g in gaps if g[1] == "RIN_OUT"] or [0])
    verdict = "OK" if normal <= 20 and after <= 23 else "TROP LONG"
    print("%s : au plus %d µs (après rx_in : %d µs ; limites 20 et 23) %s"
          % (label, normal, after, verdict))
    if top == 0:
        return normal, after
    print("%s : plus longs intervalles entre deux lectures (µs)" % label)
    seen = set()
    for g in sorted(gaps, key=lambda g: -(g[0] - (3 if g[1] == "RIN_OUT" else 0))):
        if g[0] <= (23 if g[1] == "RIN_OUT" else 20):
            break                          # le reste est dans les limites
        if (g[1], g[2]) in seen:
            continue
        seen.add((g[1], g[2]))
        print("   %4d  %s -> %s" % g)
        if len(seen) >= top:
            break
    return gaps[0][0] if gaps else 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--instruments"]:
        names = "CARRE OCTAVE CHORUS BUZZER TRIANGLE SYNC PINCE BRUIT".split()
        for i, n in enumerate(names):
            measure("4", "JOUER %d %s" % (i + 1, n), inst=i, top=6)
    else:
        measure("4", "JOUER")
        measure("3", "RECEPTION")
