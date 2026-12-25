"""Cinematic score, composed for each video's own timeline (no copyright issues - all synthesised).

The score follows the story:
  - an IMPACT (sub boom + low brass) on the first frame and on every new chapter
  - TENSION under the twist: minor chords, a ticking string ostinato, a heartbeat pulse
  - a RISER (rising noise + pitch) into the payoff
  - the PAYOFF in a major key with taiko drums and full strings
  - a soft RESOLVE under the end card

Layers: low drone (cellos/brass), string ensemble pad, felt-piano motif, ostinato, drums, FX,
all through a long hall reverb. Moods pick key, tempo and chords: wonder | triumph | hope.

    from fb import score
    score.compose(total=600, cues=[(0, "start"), (95, "chapter"), (300, "twist"), (420, "payoff")],
                  mood="wonder", out=Path("score.mp3"))
"""
from __future__ import annotations

import subprocess
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np

SR = 32000                      # plenty for music under a voice, and fast
RNG = np.random.default_rng(11)
NOTE = {n: i for i, n in enumerate("C C# D D# E F F# G G# A A# B".split())}


def hz(name: str) -> float:
    n, o = name[:-1], int(name[-1])
    return 440.0 * 2 ** ((NOTE[n] + 12 * (o + 1) - 69) / 12)


# chords as note lists; "tension" sections use the minor set of the same key
MOODS = {
    "wonder":  {"bpm": 88,  "major": [["D3", "F#3", "A3", "C#4"], ["E3", "G#3", "B3", "D4"], ["B2", "D3", "F#3", "A3"], ["G2", "B2", "D3", "F#3"]],
                "minor": [["B2", "D3", "F#3"], ["G2", "B2", "D3"], ["E3", "G3", "B3"], ["F#2", "A#2", "C#3"]], "root": "D"},
    "triumph": {"bpm": 100, "major": [["C3", "E3", "G3"], ["G2", "B2", "D3"], ["A2", "C3", "E3"], ["F2", "A2", "C3"]],
                "minor": [["A2", "C3", "E3"], ["F2", "A2", "C3"], ["D3", "F3", "A3"], ["E3", "G#3", "B3"]], "root": "C"},
    "hope":    {"bpm": 76,  "major": [["F2", "A2", "C3", "E3"], ["C3", "E3", "G3", "B3"], ["G2", "B2", "D3"], ["A2", "C3", "E3", "G3"]],
                "minor": [["A2", "C3", "E3"], ["F2", "A2", "C3"], ["D3", "F3", "A3"], ["E3", "G#3", "B3"]], "root": "A"},
}


def _t(n):
    return np.arange(n) / SR


def env(n, a, r, s=1.0):
    e = np.full(n, s)
    a, r = min(int(a * SR), n), min(int(r * SR), n)
    if a:
        e[:a] = np.linspace(0, s, a)
    if r:
        e[n - r:] *= np.linspace(1, 0, r)
    return e


def lowpass(x, cutoff):
    """One-pole low-pass (cheap, vectorised via exponential smoothing in blocks)."""
    a = np.exp(-2 * np.pi * cutoff / SR)
    y = np.empty_like(x)
    acc = 0.0
    # loop in python over a decimated signal is too slow; use scipy-free IIR via cumulative trick
    b = 1 - a
    # process in chunks with numpy's lfilter-equivalent: y[n] = b*x[n] + a*y[n-1]
    out = np.empty_like(x)
    chunk = 4096
    powers = a ** np.arange(1, chunk + 1)
    for i in range(0, len(x), chunk):
        seg = x[i:i + chunk] * b
        k = len(seg)
        # y = conv(seg, a^n) + acc * a^(n+1)
        conv = np.convolve(seg, a ** np.arange(k))[:k]
        out[i:i + k] = conv + acc * powers[:k]
        acc = out[i + k - 1]
    return out


@lru_cache(maxsize=64)
def string_note(f: float, dur: float, bright: float = 1.0) -> np.ndarray:
    """Ensemble string/brass tone: 5 detuned voices, saw-like harmonics, slow vibrato."""
    n = int(dur * SR)
    t = _t(n)
    out = np.zeros(n)
    for det in (-0.09, -0.04, 0.0, 0.05, 0.1):
        ff = f * 2 ** (det / 12)
        vib = 1 + 0.003 * np.sin(2 * np.pi * (4.8 + det * 10) * t + RNG.random() * 6)
        ph = 2 * np.pi * np.cumsum(ff * vib) / SR
        for k in range(1, 9):
            out += np.sin(k * ph + RNG.random()) * (1 / k) * (bright ** (k - 1))
    return out / 12


def piano_note(f, dur, vel=1.0):
    n = int(dur * SR)
    t = _t(n)
    tone = sum(a * np.sin(2 * np.pi * f * k * (1 + 0.0004 * k * k) * t) * np.exp(-t * (1.5 + 0.9 * k))
               for k, a in enumerate([1, .5, .3, .15, .08], start=1))
    return tone * np.minimum(1, t / 0.004) * vel * 0.3


def boom(dur=3.0):
    """Cinematic impact: sub drop + noise burst."""
    n = int(dur * SR)
    t = _t(n)
    f = 32 + 90 * np.exp(-t * 6)
    sub = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 1.4)
    noise = RNG.normal(0, 1, n) * np.exp(-t * 9)
    noise = lowpass(noise, 1800) * 0.6
    return (sub * 0.9 + noise) * 0.9


def taiko(f=70):
    n = int(0.9 * SR)
    t = _t(n)
    body = np.sin(2 * np.pi * np.cumsum(f * (1 + 0.8 * np.exp(-t * 25))) / SR) * np.exp(-t * 5)
    return (body + lowpass(RNG.normal(0, 1, n), 2500) * np.exp(-t * 30) * 0.5) * 0.6


def tick():
    n = int(0.07 * SR)
    t = _t(n)
    return np.sin(2 * np.pi * 1800 * t) * np.exp(-t * 90) * 0.08


def riser(dur=4.0):
    n = int(dur * SR)
    t = _t(n)
    x = t / dur
    noise = RNG.normal(0, 1, n)
    hi = noise - lowpass(noise, 300 + 5000 * x[-1])  # gets brighter
    hi = hi * (x ** 2) * 0.5
    tone = np.sin(2 * np.pi * np.cumsum(200 + 600 * x ** 2) / SR) * (x ** 3) * 0.25
    return hi + tone


def braam(chord, dur=5.0):
    """Low brass cluster swell (for the twist)."""
    n = int(dur * SR)
    out = sum(string_note(hz(c[:-1] + str(int(c[-1]) - 1)), dur, 1.15) for c in chord[:3])
    return out * env(n, 0.08, 2.5) * np.exp(-_t(n) * 0.35) * 0.9


def add(buf, sig, at, gain=1.0, pan=0.0):
    i = int(at * SR)
    if i >= buf.shape[1] or i < 0:
        return
    sig = sig[: buf.shape[1] - i]
    k = min(len(sig), int(0.01 * SR))
    if k > 1:
        sig = sig.copy()
        sig[-k:] *= np.linspace(1, 0, k)
    l, r = np.sqrt(0.5 * (1 - pan)), np.sqrt(0.5 * (1 + pan))
    buf[0, i:i + len(sig)] += sig * gain * l
    buf[1, i:i + len(sig)] += sig * gain * r


def reverb(x, seconds=3.2, mix=0.32):
    """Hall reverb by FFT overlap-add convolution (works for 10-minute scores)."""
    n_ir = int(seconds * SR)
    t = _t(n_ir)
    out = np.empty_like(x)
    block = 1 << 16
    size = 1 << int(np.ceil(np.log2(block + n_ir)))
    for ch in range(2):
        ir = RNG.normal(0, 1, n_ir) * np.exp(-t * 2.2)
        ir = lowpass(ir, 6000)
        ir[: int(0.03 * SR)] *= np.linspace(0, 1, int(0.03 * SR))
        IR = np.fft.rfft(ir, size)
        wet = np.zeros(len(x[ch]) + size)
        for i in range(0, len(x[ch]), block):
            seg = np.fft.irfft(np.fft.rfft(x[ch][i:i + block], size) * IR, size)
            wet[i:i + size] += seg
        wet = wet[: len(x[ch])]
        wet /= np.max(np.abs(wet)) + 1e-9
        dry = x[ch] / (np.max(np.abs(x[ch])) + 1e-9)
        out[ch] = (1 - mix) * dry + mix * wet
    return out


def sections(total: float, cues: list[tuple[float, str]]) -> list[tuple[float, float, str]]:
    """Turn cue points into (start, end, kind) sections with an intensity per kind."""
    cues = sorted([(max(0.0, t), k) for t, k in cues if t < total])
    if not cues or cues[0][0] > 0.5:
        cues.insert(0, (0.0, "start"))
    out = []
    for i, (t, k) in enumerate(cues):
        end = cues[i + 1][0] if i + 1 < len(cues) else total
        out.append((t, end, k))
    return out


INTENSITY = {"start": 2, "chapter": 1, "twist": 2, "payoff": 3, "end": 0}


def whoosh(dur=0.7):
    n = int(dur * SR)
    t = _t(n)
    x = t / dur
    noise = RNG.normal(0, 1, n)
    band = lowpass(noise, 3000) - lowpass(noise, 400)
    return band * np.sin(np.pi * x) ** 2 * 0.5


def compose(total: float, cues: list[tuple[float, str]], mood: str, out: Path, seed: int = 0,
            whooshes: list[float] | None = None) -> Path:
    global RNG
    RNG = np.random.default_rng(seed or 11)
    m = MOODS.get(mood, MOODS["hope"])
    beat = 60 / m["bpm"]
    bar = 4 * beat
    buf = np.zeros((2, int((total + 4) * SR)))
    secs = sections(total, cues)

    bar_no = 0
    for (a, b, kind) in secs:
        level = INTENSITY.get(kind, 1)
        # the intro hook: if the first section is long, only its first 20 s are "start" energy
        chords = m["minor"] if kind == "twist" else m["major"]
        if kind in ("start", "chapter", "twist", "payoff"):
            add(buf, boom(), a, 0.9 if kind != "chapter" else 0.6)
        if kind == "twist":
            add(buf, braam(m["minor"][0]), a + 0.05, 0.7)
        t = a
        while t < b - 0.2:
            ch = chords[bar_no % len(chords)]
            dur = min(bar * 2, b - t) + 1.5           # chords last 2 bars, overlap for smoothness
            bright = 0.55 + 0.15 * level
            # strings pad
            for j, note in enumerate(ch):
                s = string_note(hz(note), round(dur, 2), round(bright, 2))
                add(buf, s * env(len(s), 1.2, 1.4), t, 0.22 + 0.06 * level, pan=-0.4 + 0.8 * j / max(1, len(ch) - 1))
            # low drone (root an octave down)
            root = ch[0][:-1] + str(int(ch[0][-1]) - 1)
            d = string_note(hz(root), round(dur, 2), 0.5)
            add(buf, d * env(len(d), 1.5, 1.5), t, 0.28 + 0.05 * level)
            # piano motif: sparse in calm parts, arpeggio in high energy
            steps = 4 if level <= 1 else 8
            for k in range(steps):
                note = ch[(k * 2) % len(ch)]
                f = hz(note) * 2
                add(buf, piano_note(f, 2.2, 0.7 + 0.1 * (k == 0)), t + k * (bar * 2 / steps), 0.5 if level else 0.35,
                    pan=-0.3 + 0.6 * (k % 2))
            # tension: ticking ostinato + heartbeat
            if level == 2:
                for k in range(int(bar * 2 / (beat / 2))):
                    add(buf, tick(), t + k * beat / 2, 1.0, pan=0.5)
                for k in range(4):
                    add(buf, taiko(52), t + k * bar / 2, 0.35)
                    add(buf, taiko(48), t + k * bar / 2 + 0.22, 0.25)
            # payoff: taiko on every beat, bigger hits on bar starts
            if level == 3:
                for k in range(8):
                    add(buf, taiko(70 if k % 4 else 60), t + k * beat, 0.55 if k % 4 else 0.85)
            t += bar * 2
            bar_no += 1
        # riser into the next section if that one is a twist or payoff
        nxt = [s for s in secs if s[0] == b]
        if nxt and nxt[0][2] in ("twist", "payoff") and b - a > 5:
            add(buf, riser(4.0), b - 4.0, 0.8)

    for w in whooshes or []:   # a soft whoosh on each picture change (peaks right at the cut)
        add(buf, whoosh(), w - 0.45, 0.35, pan=RNG.uniform(-0.5, 0.5))
    buf = buf[:, : int(total * SR)]
    fade = int(min(4.0, total / 4) * SR)
    buf[:, -fade:] *= np.linspace(1, 0, fade)
    buf = reverb(buf)
    buf = np.tanh(buf * 1.3) / np.tanh(1.3)
    buf /= np.max(np.abs(buf)) + 1e-9
    buf *= 0.9
    wav = out.with_suffix(".wav")
    pcm = (np.clip(buf.T, -1, 1) * 32767).astype("<i2")
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(wav), "-af",
                    "highpass=f=28,loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "48000", "-b:a", "192k", str(out)],
                   check=True)
    wav.unlink()
    return out


def cues_from_scenes(scenes, total: float) -> list[tuple[float, str]]:
    """Cue points from a parsed script: chapters by label; THE TWIST / payoff found by their labels,
    otherwise the twist is ~60% in and the payoff ~80% in."""
    cues = [(0.0, "start")]
    twist = payoff = None
    for s in scenes:
        lab = (getattr(s, "chapter", "") or "").upper()
        if not lab:
            continue
        if "TWIST" in lab or "BUT" in lab.split():
            twist = twist or s.start
        elif any(w in lab for w in ("TODAY", "LEGACY", "PAYOFF", "VICTORY", "REMEMBER")):
            payoff = payoff or s.start
        else:
            cues.append((s.start, "chapter"))
    first_ch = min([t for t, k in cues if k == "chapter"] or [total * 0.15])
    cues.append((min(max(first_ch, 15.0), total * 0.2), "chapter"))  # end of the hook
    cues.append((twist if twist else total * 0.6, "twist"))
    cues.append((payoff if payoff else total * 0.8, "payoff"))
    return sorted(set(cues))
