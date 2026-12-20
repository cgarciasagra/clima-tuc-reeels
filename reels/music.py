"""Compone una base POP movida (batería, bajo, acordes con bombeo y melodía) nueva para cada reel.
Es 100 % original: no tiene derechos de autor ni reclamos de Facebook o Instagram."""
import random
import wave
from pathlib import Path

import numpy as np
from scipy.signal import butter, sosfilt

SR = 44100

# Progresiones pop clásicas (grados en semitonos desde la tónica, acorde mayor/menor)
PROGRESSIONS = [
    [(0, "M"), (7, "M"), (9, "m"), (5, "M")],     # I – V – vi – IV
    [(9, "m"), (5, "M"), (0, "M"), (7, "M")],     # vi – IV – I – V
    [(0, "M"), (9, "m"), (5, "M"), (7, "M")],     # I – vi – IV – V
    [(5, "M"), (7, "M"), (9, "m"), (0, "M")],     # IV – V – vi – I
]
TRIAD = {"M": [0, 4, 7], "m": [0, 3, 7]}


def f(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def saw(freq, t):
    return 2 * ((freq * t) % 1.0) - 1


def place(buf, start, sig, pan=0.0):
    i0 = int(start * SR)
    if i0 >= len(buf):
        return
    s = sig[: len(buf) - i0]
    buf[i0:i0 + len(s), 0] += s * (1 - pan)
    buf[i0:i0 + len(s), 1] += s * (1 + pan)


def filt(x, kind, cutoff):
    sos = butter(2, cutoff, kind, fs=SR, output="sos")
    return sosfilt(sos, x).astype(np.float32)


def kick(rng):
    n = int(0.35 * SR)
    t = np.arange(n) / SR
    freq = 45 + 110 * np.exp(-t * 28)
    ph = 2 * np.pi * np.cumsum(freq) / SR
    return (np.sin(ph) * np.exp(-t * 9) * 0.9).astype(np.float32)


def clap(rng):
    n = int(0.22 * SR)
    t = np.arange(n) / SR
    noise = filt(np.random.default_rng(rng.randint(0, 9999)).standard_normal(n).astype(np.float32), "bandpass", [900, 5000])
    env = np.exp(-t * 22) + 0.6 * np.exp(-((t - 0.012) % 0.011) * 300) * (t < 0.035)
    tone = np.sin(2 * np.pi * 190 * t) * np.exp(-t * 30) * 0.3
    return ((noise * env * 0.5) + tone).astype(np.float32)


def hat(rng, open_=False):
    n = int((0.18 if open_ else 0.05) * SR)
    t = np.arange(n) / SR
    noise = filt(np.random.default_rng(rng.randint(0, 9999)).standard_normal(n).astype(np.float32), "highpass", 7500)
    return (noise * np.exp(-t * (18 if open_ else 70)) * 0.22).astype(np.float32)


def compose(duration: float, out: Path, rng: random.Random) -> Path:
    bpm = rng.uniform(112, 124)
    beat = 60 / bpm
    n = int((duration + 1) * SR)
    drums = np.zeros((n, 2), np.float32)
    music = np.zeros((n, 2), np.float32)
    root = rng.choice([55, 57, 58, 60, 62, 64])          # Sol, La, Sib, Do, Re, Mi
    prog = rng.choice(PROGRESSIONS)
    bar = beat * 4
    K, C, HC, HO = kick(rng), clap(rng), hat(rng), hat(rng, True)
    hat16 = rng.random() < 0.5
    pump = np.ones(n, np.float32)                       # "bombeo" típico del pop: los acordes respiran con el bombo
    pk = int(beat * SR)
    curve = (1 - 0.65 * np.exp(-np.arange(pk) / SR * 9)).astype(np.float32)

    b = 0
    while b * beat < duration + 0.5:
        t0 = b * beat
        place(drums, t0, K)
        i0 = int(t0 * SR)
        pump[i0:i0 + pk] = curve[: max(0, min(pk, n - i0))]
        if b % 2 == 1:
            place(drums, t0, C * 0.8)
        steps = 4 if hat16 else 2
        for s in range(steps):
            if steps == 2 and s == 0:
                continue
            place(drums, t0 + s * beat / steps, (HO if (s == steps // 2 and b % 4 == 3) else HC) * rng.uniform(0.7, 1.0),
                  pan=rng.uniform(-0.3, 0.3))
        b += 1

    t, ci = 0.0, 0
    lead_pattern = [rng.choice([0, 1, 2, None]) for _ in range(8)]
    while t < duration + 0.5:
        deg, q = prog[ci % len(prog)]
        notes = [root + deg + iv for iv in TRIAD[q]]
        k = int(bar * SR)
        tt = np.arange(k) / SR
        # Acordes: saws desafinados (estilo supersaw) filtrados
        chord = np.zeros(k, np.float32)
        for m in notes + [notes[0] + 12]:
            for d in (-0.006, 0.0, 0.007):
                chord += saw(f(m) * (1 + d), tt + rng.random())
        chord = filt(chord, "lowpass", 2600) * 0.045
        place(music, t, chord * np.linspace(1, 0.85, k), pan=0.0)
        # Bajo en corcheas con octava
        for e in range(8):
            kk = int(beat / 2 * SR * 0.9)
            te = np.arange(kk) / SR
            m = root + deg - 24 + (12 if e % 2 else 0)
            bs = filt(saw(f(m), te), "lowpass", 600) * np.exp(-te * 5) * 0.32
            place(music, t + e * beat / 2, bs.astype(np.float32))
        # Melodía pluck (gancho que se repite)
        for e, idx in enumerate(lead_pattern):
            if idx is None:
                continue
            kk = int(0.4 * SR)
            te = np.arange(kk) / SR
            m = notes[idx] + 12
            pl = (np.sign(np.sin(2 * np.pi * f(m) * te)) * 0.4 + np.sin(2 * np.pi * f(m) * te)) * np.exp(-te * 9)
            place(music, t + e * beat / 2, (filt(pl.astype(np.float32), "lowpass", 4500) * 0.07), pan=rng.choice([-0.35, 0.35]))
        t += bar
        ci += 1

    music *= pump[:, None]
    mix = drums + music
    # Eco corto para dar aire
    d = int(beat * 0.75 * SR)
    mix[d:] += mix[:-d][:, ::-1] * 0.12
    mix = mix[: int(duration * SR)]
    fi, fo = int(0.01 * SR), int(0.5 * SR)
    mix[:fi] *= np.linspace(0, 1, fi)[:, None]
    mix[-fo:] *= np.linspace(1, 0, fo)[:, None]
    mix = np.tanh(mix * 1.4)                            # saturación suave para que suene "lleno"
    mix /= max(1e-6, np.abs(mix).max()) / 0.85
    with wave.open(str(out), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((mix * 32767).astype(np.int16).tobytes())
    return out
