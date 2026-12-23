"""ay_render.py : le son de l'AY-3-8912, à partir des écritures du programme.

Le CPC simulé (tools/cpcsim.py) note chaque écriture dans un registre de l'AY
avec son instant, en µs (cpc.ay_writes).  Ce module en refait le son : voies
carrées A, B et C, bruit, enveloppe, mélangeur, volumes.  Il vient de SEQ-16
(même auteur, même licence), en mono comme le haut-parleur du CPC, et avec un
filtre plus propre pour passer à 44,1 kHz.

    pcm = render(cpc.ay_writes, duree_us)     # tableau (n,) en float32

Horloge de l'AY sur le CPC : 1 MHz, soit un pas toutes les 8 µs (125 kHz).
Il faut numpy.
"""
import numpy as np

TICK = 8                      # µs par pas de l'AY (1 MHz / 8)
RATE = 44100
# Table du DAC de l'AY (Ayumi, Peter Sovietov, licence MIT)
DAC = np.array([0.0, 0.00999465934234, 0.01445029373620, 0.02105745021740,
                0.03070115205620, 0.04554818036160, 0.06449988555730, 0.10736629282100,
                0.12658884565500, 0.20498970016000, 0.29221026932200, 0.37283894102400,
                0.49253070878200, 0.63532463569100, 0.80558480201400, 1.0], dtype=np.float32)


def _lfsr():
    """Suite du bruit de l'AY : registre à décalage de 17 bits."""
    out = np.empty(131071, dtype=np.uint8)
    r = 1
    for i in range(131071):
        bit = (r ^ (r >> 3)) & 1
        r = (r >> 1) | (bit << 16)
        out[i] = r & 1
    return out


NOISE = _lfsr()


def _env_levels(shape, k):
    """Niveau (0-15) de l'enveloppe après k pas depuis son départ."""
    att = bool(shape & 4)
    if not shape & 8:                         # formes 0 à 7 : une rampe, puis 0
        first = k if att else 15 - k
        return np.where(k < 16, first, 0)
    alt, hold = bool(shape & 2), bool(shape & 1)
    cycle, pos = k // 16, k % 16
    if hold:
        first = pos if att else 15 - pos
        final = 15 if att ^ alt else 0
        return np.where(k < 16, first, final)
    up = ((cycle % 2 == 1) & alt) ^ att
    return np.where(up, pos, 15 - pos)


class AY:
    def __init__(self):
        self.r = [0] * 16
        self.r[7] = 0x3F
        self.tone_pos = [0, 0, 0]
        self.tone_bit = [0, 0, 0]
        self.noise_pos = 0
        self.noise_idx = 0
        self.env_pos = 0
        self.env_k = 0

    def write(self, reg, val):
        self.r[reg] = val & 0xFF
        if reg == 13:                         # nouvelle forme : l'enveloppe repart
            self.env_pos = 0
            self.env_k = 0

    def run(self, n):
        """n pas de 8 µs, les trois voies mélangées."""
        r = self.r
        k = np.arange(n, dtype=np.int64)
        # bruit
        np_ = max(1, r[6] & 31) * 2
        noise = NOISE[(self.noise_idx + (self.noise_pos + k) // np_) % 131071]
        tot = self.noise_pos + n
        self.noise_idx = (self.noise_idx + tot // np_) % 131071
        self.noise_pos = tot % np_
        # enveloppe
        ep = max(1, r[11] | (r[12] << 8)) * 2
        env = _env_levels(r[13] & 15, self.env_k + (self.env_pos + k) // ep)
        tot = self.env_pos + n
        self.env_k += tot // ep
        self.env_pos = tot % ep
        if self.env_k > 1 << 20:              # (formes répétées : on garde la phase)
            self.env_k = 16 + self.env_k % 32
        out = np.zeros(n, dtype=np.float32)
        for c in range(3):
            tp = max(1, r[2 * c] | ((r[2 * c + 1] & 15) << 8))
            if self.tone_pos[c] >= tp:        # période raccourcie en route : bascule
                self.tone_pos[c] = 0
                self.tone_bit[c] ^= 1
            tone = (self.tone_bit[c] ^ (((self.tone_pos[c] + k) // tp) & 1)).astype(np.uint8)
            tot = self.tone_pos[c] + n
            self.tone_bit[c] ^= (tot // tp) & 1
            self.tone_pos[c] = tot % tp
            gate = (tone | (r[7] >> c) & 1) & (noise | (r[7] >> (c + 3)) & 1)
            v = r[8 + c]
            out += DAC[env if v & 16 else np.full(n, v & 15)] * gate
        return out


def render(writes, duration_us, start_us=0):
    """Son mono à 44,1 kHz des écritures [(instant µs, registre, valeur)]."""
    ay = AY()
    total = duration_us // TICK
    x = np.zeros(total, dtype=np.float32)
    pos = 0
    for t, reg, val in sorted(writes, key=lambda w: w[0]):
        tick = min(total, max(0, t - start_us) // TICK)
        if tick > pos:
            x[pos:tick] = ay.run(tick - pos)
            pos = tick
        if reg < 16:
            ay.write(reg, val)
    if pos < total:
        x[pos:] = ay.run(total - pos)
    x = resample(x, 1_000_000 / TICK, RATE)
    return x - moving_average(x, 4410)         # l'AY ne sort que du positif


def resample(x, src, dst, cut=19_000.0, taps=80):
    """src -> dst Hz : sinus cardinal fenêtré (Blackman), coupé à cut Hz."""
    n = int(len(x) * dst / src)
    x = np.concatenate([np.zeros(taps // 2, np.float32), x, np.zeros(taps, np.float32)])
    fc = cut / src
    out = np.empty(n, dtype=np.float32)
    for a in range(0, n, 1 << 15):
        c = np.arange(a, min(n, a + (1 << 15))) * (src / dst)
        i0 = c.astype(np.int64)
        d = np.arange(taps)[None, :] - taps // 2 + 1 - (c - i0)[:, None]
        w = 0.42 + 0.5 * np.cos(2 * np.pi * d / taps) + 0.08 * np.cos(4 * np.pi * d / taps)
        h = 2 * fc * np.sinc(2 * fc * d) * w
        out[a:a + len(c)] = (x[i0[:, None] + np.arange(taps)[None, :] + 1] * h).sum(axis=1)
    return out


def moving_average(x, width):
    """Moyenne glissante centrée de x sur width échantillons."""
    cs = np.concatenate([[0.0], np.cumsum(x, dtype=np.float64)])
    n = len(x)
    lo = np.clip(np.arange(n) - width // 2, 0, n)
    hi = np.clip(np.arange(n) + (width - width // 2), 0, n)
    return ((cs[hi] - cs[lo]) / np.maximum(hi - lo, 1)).astype(np.float32)
