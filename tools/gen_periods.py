"""gen_periods.py : table des périodes de l'AY pour les 128 notes MIDI.

AY-3-8912 du CPC cadencé à 1 MHz : fréquence = 1 000 000 / (16 x période).
Note MIDI 69 = La 440 Hz.  Les notes trop graves (période > 4095) sont
ramenées à 4095.  Deux notes de plus de chaque côté, pour la molette de
hauteur (+-2 demi-tons).

    python tools/gen_periods.py        (écrit src/periods.asm)
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "src", "periods.asm")


def period(note):
    freq = 440.0 * 2 ** ((note - 69) / 12)
    return min(4095, max(1, round(1_000_000 / (16 * freq))))


def main():
    lines = ["; Généré par tools/gen_periods.py : période de l'AY (1 MHz) par note MIDI",
             "        dw %d,%d      ; deux demi-tons sous la note 0" % (period(-2), period(-1)),
             "periods:"]
    for base in range(0, 128, 8):
        vals = ",".join("%d" % period(n) for n in range(base, base + 8))
        lines.append("        dw %s      ; notes %d-%d" % (vals, base, base + 7))
    lines.append("        dw %d,%d      ; et deux au-dessus de la note 127" % (period(128), period(129)))
    open(OUT, "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")
    print("OK :", OUT)


if __name__ == "__main__":
    main()
