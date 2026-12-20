"""Compose the three original Reel tracks (no copyright issues): wonder, triumph, hope.

Felt-piano arpeggios over warm pads and bass, with a soft pulse that builds. Each starts with the
melody straight away (Reels need energy in the first second) and lasts ~64 s so it can loop.

Run once:  python tools/make_music.py   -> assets/music/wonder.mp3, triumph.mp3, hope.mp3
"""
from __future__ import annotations

import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

SR = 44100
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "music"
rng = np.random.default_rng(7)

NOTE = {n: i for i, n in enumerate("C C# D D# E F F# G G# A A# B".split())}


def hz(name: str) -> float:
    n, octv = name[:-1], int(name[-1])
    return 440.0 * 2 ** ((NOTE[n] + 12 * (octv + 1) - 69) / 12)


def env_adsr(n, a, d, s, r, sr=SR):
    a, d, r = int(a * sr), int(d * sr), int(r * sr)
    sus = max(n - a - d - r, 0)
    e = np.concatenate([np.linspace(0, 1, max(a, 1)), np.linspace(1, s, max(d, 1)),
                        np.full(sus, s), np.linspace(s, 0, max(r, 1))])
    return e[:n] if len(e) >= n else np.pad(e, (0, n - len(e)))


def piano(f, dur, vel=1.0):
    n = int(dur * SR)
    t = np.arange(n) / SR
    tone = np.zeros(n)
    for k, amp in enumerate([1, .55, .32, .18, .1, .06], start=1):
        fk = f * k * (1 + 0.0004 * k * k)               # slight stiffness -> piano-like
        tone += amp * np.sin(2 * np.pi * fk * t) * np.exp(-t * (1.6 + 0.9 * k))
    hammer = rng.normal(0, 1, n) * np.exp(-t * 140) * 0.015
    soft = np.minimum(1, t / 0.004)                     # felt: soft attack
    return (tone + hammer) * soft * vel * 0.32


def bell(f, dur, vel=1.0):
    n = int(dur * SR)
    t = np.arange(n) / SR
    out = sum(a * np.sin(2 * np.pi * f * m * t) * np.exp(-t * dcy)
              for m, a, dcy in [(1, 1, 1.2), (2.76, .5, 2.0), (5.4, .25, 3.0), (8.93, .1, 4.5)])
    return out * vel * 0.12


def pad(freqs, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    out = np.zeros(n)
    for f in freqs:
        for det in (-0.12, 0.0, 0.13):
            ff = f * 2 ** (det / 12)
            out += np.sin(2 * np.pi * ff * t) + 0.35 * np.sin(4 * np.pi * ff * t) + 0.12 * np.sin(6 * np.pi * ff * t)
    out *= env_adsr(n, 1.2, 0.5, 0.85, 1.4) / (len(freqs) * 3)
    return out * 0.5


def bass(f, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    return (np.sin(2 * np.pi * f * t) + 0.25 * np.sin(4 * np.pi * f * t)) * env_adsr(n, 0.02, 0.3, 0.7, 0.4) * 0.35


def kick(dur=0.35):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = 45 + 80 * np.exp(-t * 30)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9) * 0.6


def tom(f=90, dur=0.6):
    n = int(dur * SR)
    t = np.arange(n) / SR
    body = np.sin(2 * np.pi * np.cumsum(f * (1 + 0.6 * np.exp(-t * 18))) / SR) * np.exp(-t * 6)
    return (body + rng.normal(0, 1, n) * np.exp(-t * 40) * 0.15) * 0.45


def shaker(dur=0.08):
    n = int(dur * SR)
    t = np.arange(n) / SR
    x = rng.normal(0, 1, n) * np.exp(-t * 60)
    return np.diff(x, prepend=0) * 0.006  # crude high-pass, very soft


def add(buf, sig, at, pan=0.0):
    i = int(at * SR)
    if i >= buf.shape[1]:
        return
    sig = sig[: buf.shape[1] - i].copy()
    k = min(len(sig), int(0.012 * SR))       # short fade-out: no clicks when a sound is cut
    if k > 1:
        sig[-k:] *= np.linspace(1, 0, k)
    l, r = np.sqrt(0.5 * (1 - pan)), np.sqrt(0.5 * (1 + pan))
    buf[0, i:i + len(sig)] += sig * l
    buf[1, i:i + len(sig)] += sig * r


def reverb(x, seconds=2.6, mix=0.28):
    n = int(seconds * SR)
    t = np.arange(n) / SR
    out = np.empty_like(x)
    for ch in range(2):
        ir = rng.normal(0, 1, n) * np.exp(-t * 3.2)
        ir[:int(0.02 * SR)] *= np.linspace(0, 1, int(0.02 * SR))
        L = x.shape[1] + n
        size = 1 << (L - 1).bit_length()
        wet = np.fft.irfft(np.fft.rfft(x[ch], size) * np.fft.rfft(ir, size), size)[: x.shape[1]]
        wet /= np.max(np.abs(wet)) + 1e-9
        dry = x[ch] / (np.max(np.abs(x[ch])) + 1e-9)
        out[ch] = (1 - mix) * dry + mix * wet
    return out


def song(chords, bpm, length, style):
    beat = 60 / bpm
    bar = 4 * beat
    buf = np.zeros((2, int(length * SR)))
    bars = int(length / bar)
    for b in range(bars):
        chord = chords[b % len(chords)]
        t0 = b * bar
        section = b / bars                                   # 0 .. 1 : builds up
        add(buf, pad([hz(n) for n in chord["pad"]], bar + 1.2), t0)
        if b >= 2 or style == "triumph":
            add(buf, bass(hz(chord["bass"]), bar * 0.95), t0)
        arp = chord["arp"]
        steps = 8
        for k in range(steps):
            note = arp[k % len(arp)]
            vel = 0.75 + 0.25 * (k % 4 == 0) + 0.15 * section
            add(buf, piano(hz(note), 1.8, vel), t0 + k * beat / 2, pan=-0.25 + 0.5 * (k % 2))
        if style == "wonder" and b % 2 == 1:
            add(buf, bell(hz(chord["arp"][-1]) * 2, 3.0, 0.8), t0 + 3 * beat, pan=0.4)
        if style in ("triumph", "hope") and b >= (2 if style == "triumph" else 4):
            for k in range(4):
                add(buf, kick(), t0 + k * beat)
        if style == "triumph" and b >= 4:
            add(buf, tom(95), t0 + 3.5 * beat, pan=-0.3)
            add(buf, tom(75), t0 + 3.75 * beat, pan=0.3)
        if b >= 3 and style != "wonder":
            for k in range(8):
                add(buf, shaker(), t0 + k * beat / 2 + 0.01, pan=0.5)
    # gentle swell, then master
    swell = np.minimum(1, 0.75 + 0.25 * np.arange(buf.shape[1]) / buf.shape[1])
    buf *= swell
    buf = reverb(buf, mix=0.3 if style != "triumph" else 0.22)
    buf = np.tanh(buf * 1.4) / np.tanh(1.4)          # soft saturation = glue
    buf /= np.max(np.abs(buf)) + 1e-9
    return buf * 0.89


def write(name, data):
    OUT.mkdir(parents=True, exist_ok=True)
    wav = OUT / f"{name}.wav"
    pcm = (np.clip(data.T, -1, 1) * 32767).astype("<i2")
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    mp3 = OUT / f"{name}.mp3"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(wav), "-af",
                    "highpass=f=30,lowpass=f=15000,loudnorm=I=-15:TP=-1.5:LRA=9",
                    "-ar", "44100", "-b:a", "192k", str(mp3)], check=True)
    wav.unlink()
    print("wrote", mp3)


SONGS = {
    # awe & discovery: lydian colour in D
    "wonder": (96, [
        {"pad": ["D3", "F#3", "A3", "C#4"], "bass": "D2", "arp": ["D4", "A4", "C#5", "E5", "F#5", "E5", "C#5", "A4"]},
        {"pad": ["E3", "G#3", "B3", "D4"], "bass": "D2", "arp": ["E4", "B4", "D5", "G#5", "F#5", "D5", "B4", "G#4"]},
        {"pad": ["B2", "D3", "F#3", "A3"], "bass": "B1", "arp": ["B3", "F#4", "A4", "D5", "F#5", "D5", "A4", "F#4"]},
        {"pad": ["G2", "B2", "D3", "F#3"], "bass": "G1", "arp": ["G3", "D4", "F#4", "B4", "D5", "B4", "F#4", "D4"]},
    ]),
    # vindication & victory: I V vi IV in C, driving
    "triumph": (112, [
        {"pad": ["C3", "E3", "G3"], "bass": "C2", "arp": ["C4", "G4", "C5", "E5", "G5", "E5", "C5", "G4"]},
        {"pad": ["G2", "B2", "D3"], "bass": "G1", "arp": ["B3", "D4", "G4", "B4", "D5", "B4", "G4", "D4"]},
        {"pad": ["A2", "C3", "E3"], "bass": "A1", "arp": ["A3", "E4", "A4", "C5", "E5", "C5", "A4", "E4"]},
        {"pad": ["F2", "A2", "C3"], "bass": "F1", "arp": ["A3", "C4", "F4", "A4", "C5", "A4", "F4", "C4"]},
    ]),
    # bittersweet -> warm: vi IV I V in C
    "hope": (82, [
        {"pad": ["A2", "C3", "E3", "G3"], "bass": "A1", "arp": ["A3", "E4", "G4", "C5", "E5", "C5", "G4", "E4"]},
        {"pad": ["F2", "A2", "C3", "E3"], "bass": "F1", "arp": ["F3", "C4", "E4", "A4", "C5", "A4", "E4", "C4"]},
        {"pad": ["C3", "E3", "G3", "B3"], "bass": "C2", "arp": ["C4", "G4", "B4", "E5", "G5", "E5", "B4", "G4"]},
        {"pad": ["G2", "B2", "D3", "F#3"], "bass": "G1", "arp": ["G3", "D4", "G4", "B4", "D5", "B4", "G4", "D4"]},
    ]),
}

if __name__ == "__main__":
    for name in sys.argv[1:] or SONGS:
        bpm, chords = SONGS[name]
        write(name, song(chords, bpm, 64.0, name))
