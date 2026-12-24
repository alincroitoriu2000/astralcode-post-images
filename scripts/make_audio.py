#!/usr/bin/env python3
"""
Original, royalty-free soundtrack for AstralCode Reels, synthesised from scratch
(no samples, no third-party music): calm, professional lo-fi with soft pads,
a plucked arpeggio, a gentle beat, plus subtle whoosh / pop / chime effects
timed to the video's scene changes.

Usage: python3 make_audio.py out.wav [seed] [duration] [events-json]
"""
import json
import sys
import wave

import numpy as np

SR = 48000

# Calm progressions (semitone offsets from the key root, 7th chords).
PROGRESSIONS = [
    [[0, 4, 7, 11], [9, 12, 16, 19], [5, 9, 12, 16], [7, 11, 14, 17]],   # Imaj7 vi7 IVmaj7 V
    [[0, 4, 7, 11], [5, 9, 12, 16], [2, 5, 9, 12], [7, 11, 14, 17]],     # Imaj7 IVmaj7 ii7 V
    [[9, 12, 16, 19], [5, 9, 12, 16], [0, 4, 7, 11], [7, 11, 14, 17]],   # vi7 IVmaj7 Imaj7 V
]
KEYS = [48, 50, 53, 55, 57]  # C3 D3 F3 G3 A3


def midi_hz(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def env(n, a, r):
    e = np.ones(n)
    a, r = int(a * SR), int(r * SR)
    if a:
        e[:a] = np.linspace(0, 1, a)
    if r:
        e[-r:] *= np.linspace(1, 0, r)
    return e


def pad(freqs, dur):
    t = np.arange(int(dur * SR)) / SR
    out = np.zeros_like(t)
    for f in freqs:
        for det in (-0.12, 0.0, 0.12):           # gentle chorus
            ff = f * 2 ** (det / 12)
            out += np.sin(2 * np.pi * ff * t) + 0.25 * np.sin(4 * np.pi * ff * t)
    return out / (len(freqs) * 3) * env(len(t), 0.6, 0.8)


def pluck(f, dur=1.2):
    t = np.arange(int(dur * SR)) / SR
    tone = np.sin(2 * np.pi * f * t) + 0.35 * np.sin(4 * np.pi * f * t) + 0.12 * np.sin(6 * np.pi * f * t)
    return tone * np.exp(-t * 4.5) * env(len(t), 0.004, 0.05)


def kick():
    t = np.arange(int(0.35 * SR)) / SR
    f = 110 * np.exp(-t * 18) + 42
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9)


def hat(rng):
    n = int(0.06 * SR)
    x = rng.standard_normal(n)
    x = np.diff(x, prepend=0)                     # crude high-pass
    return x * np.exp(-np.arange(n) / SR * 70) * 0.25


def whoosh(rng, dur=0.7):
    n = int(dur * SR)
    noise = rng.standard_normal(n)
    out, y, k = np.zeros(n), 0.0, np.linspace(0.02, 0.35, n)  # rising low-pass sweep
    for i in range(n):
        y += k[i] * (noise[i] - y)
        out[i] = y
    return out * np.sin(np.linspace(0, np.pi, n)) ** 2 * 1.6


def pop(f=880):
    t = np.arange(int(0.12 * SR)) / SR
    return np.sin(2 * np.pi * f * t * (1 + 0.6 * np.exp(-t * 40))) * np.exp(-t * 38) * 0.6


def chime(root_hz):
    out = np.zeros(int(1.8 * SR))
    for i, m in enumerate([0, 7, 12, 16]):
        p = pluck(root_hz * 4 * 2 ** (m / 12), 1.6) * 0.5
        s = int(i * 0.07 * SR)
        out[s:s + len(p)] += p[: len(out) - s]
    return out


def hit(rng):
    """Soft cinematic impact: sub drop plus a short filtered noise burst."""
    t = np.arange(int(0.9 * SR)) / SR
    f = 70 * np.exp(-t * 6) + 32
    sub = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 4.5)
    noise = rng.standard_normal(len(t))
    y, out = 0.0, np.zeros(len(t))
    for i in range(int(0.25 * SR)):
        y += 0.08 * (noise[i] - y)
        out[i] = y
    return sub * 0.9 + out * np.exp(-t * 18) * 2.2


def riser(rng, dur=1.2):
    """Rising filtered noise plus an upward sine sweep, into the CTA."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    noise = rng.standard_normal(n)
    out, y, k = np.zeros(n), 0.0, np.linspace(0.01, 0.5, n)
    for i in range(n):
        y += k[i] * (noise[i] - y)
        out[i] = y
    sweep = np.sin(2 * np.pi * np.cumsum(np.linspace(200, 900, n)) / SR) * 0.15
    return (out * 1.2 + sweep) * (t / dur) ** 2


def scribble(rng, dur=0.5):
    """Marker-on-paper rustle for the hand-drawn strokes."""
    n = int(dur * SR)
    x = np.diff(rng.standard_normal(n), prepend=0)
    mod = 0.5 + 0.5 * np.sin(2 * np.pi * 9 * np.arange(n) / SR) ** 2
    return x * mod * np.sin(np.linspace(0, np.pi, n)) * 0.18


def clap(rng):
    n = int(0.18 * SR)
    x = np.diff(rng.standard_normal(n), prepend=0)
    e = np.exp(-np.arange(n) / SR * 30)
    return x * e * 0.35


def place(track, clip, at):
    s = int(at * SR)
    if s >= len(track):
        return
    e = min(len(track), s + len(clip))
    track[s:e] += clip[: e - s]


def reverb(x, mix=0.25):
    out = x.copy()
    for d, g in ((0.029, 0.5), (0.037, 0.45), (0.061, 0.35), (0.089, 0.3), (0.127, 0.22)):
        k = int(d * SR)
        y = np.zeros_like(x)
        y[k:] = x[:-k] * g
        for _ in range(3):                          # a few feedback taps
            y[k:] += y[:-k] * g * 0.5
        out += y * mix
    return out


def bpm_for(seed, energetic=False):
    return (100 + (seed % 4) * 4) if energetic else (84 + (seed % 3) * 4)


def render(seed, duration, events, energetic=False):
    rng = np.random.default_rng(seed)
    root = KEYS[seed % len(KEYS)]
    prog = PROGRESSIONS[(seed // len(KEYS)) % len(PROGRESSIONS)]
    bpm = bpm_for(seed, energetic)
    beat = 60 / bpm
    bar = beat * 4
    n = int(duration * SR)
    music, drums, sfx = np.zeros(n), np.zeros(n), np.zeros(n)

    t, i = 0.0, 0
    while t < duration:
        chord = [midi_hz(root + x) for x in prog[i % len(prog)]]
        place(music, pad(chord, bar + 0.8) * 0.5, t)
        arp = [chord[0] * 2, chord[2] * 2, chord[1] * 2, chord[3] * 2]
        for s in range(8):                           # eighth-note arpeggio
            if rng.random() < 0.85:
                place(music, pluck(arp[s % 4] * (2 if s in (3, 7) else 1)) * 0.22, t + s * beat / 2)
        place(music, pluck(chord[0] / 2, 2.0) * 0.35, t)   # bass note
        for b in range(4):
            if energetic:                            # groove from the first frame
                if b in (0, 2) or (b == 3 and rng.random() < 0.4):
                    place(drums, kick() * 0.6, t + b * beat + (beat / 2 if b == 3 else 0))
                if b in (1, 3):
                    place(drums, clap(rng), t + b * beat)
                place(drums, hat(rng), t + b * beat)
                place(drums, hat(rng) * 0.7, t + b * beat + beat / 2)
            elif t > beat * 3.5:                     # beat enters after the intro
                if b in (0, 2):
                    place(drums, kick() * 0.55, t + b * beat)
                place(drums, hat(rng), t + b * beat + beat / 2)
        t += bar
        i += 1

    root_hz = midi_hz(root)
    for ev in events:
        kind, at = ev["type"], ev["at"]
        if kind == "whoosh":
            place(sfx, whoosh(rng) * 0.35, max(0, at - 0.45))
        elif kind == "pop":
            place(sfx, pop(root_hz * 8) * 0.5, at)
        elif kind == "chime":
            place(sfx, chime(root_hz) * 0.45, at)
        elif kind == "hit":
            place(sfx, hit(rng) * 0.55, at)
        elif kind == "riser":
            place(sfx, riser(rng) * 0.3, at)
        elif kind == "scribble":
            place(sfx, scribble(rng), at)

    mix = reverb(music) + drums + sfx
    # energetic: no fade, the loop restarts on the downbeat; calm: soft fades
    mix *= env(n, 0.0, 0.12) if energetic else env(n, 0.3, 1.6)
    peak = np.max(np.abs(mix)) or 1.0
    mix = np.tanh(mix / peak * 1.2) * 0.8            # gentle limiting, -2 dBFS-ish
    left = mix + np.roll(reverb(music, 0.15), 240) * 0.05
    right = mix + np.roll(reverb(music, 0.15), -240) * 0.05
    return np.stack([left, right], axis=1)


def write_wav(path, stereo):
    data = (np.clip(stereo, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())


if __name__ == "__main__":
    out = sys.argv[1]
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    dur = float(sys.argv[3]) if len(sys.argv) > 3 else 15.0
    events = json.loads(sys.argv[4]) if len(sys.argv) > 4 else []
    write_wav(out, render(seed, dur, events))
