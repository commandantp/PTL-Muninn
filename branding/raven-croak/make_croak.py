#!/usr/bin/env python3
"""Makes app/Resources/raven-croak.wav: "croa croa", drawn from nothing but arithmetic.

No recording is used, so the sound is under the license of PTL Muninn like the rest.
A raven's voice is a buzz (a stack of harmonics, rough because it comes in fast pulses)
shaped by the throat (a few resonances that open as the beak does). Standard library only.

    python3 branding/raven-croak/make_croak.py
"""
import math
import random
import struct
import wave
from pathlib import Path

RATE = 44100
OUT = Path(__file__).resolve().parents[2] / "app" / "Resources" / "raven-croak.wav"


def croak(length: float, pitch: float, seed: int) -> list[float]:
    dice = random.Random(seed)
    n = int(length * RATE)
    buzz, phase, pulse, drift = [], 0.0, 0.0, 0.0
    for i in range(n):
        x = i / n
        drift += (dice.gauss(0, 1) - drift) * 0.004
        # The pitch lifts in the middle, then falls away.
        f0 = pitch * (0.86 + 0.24 * math.sin(math.pi * min(1, x * 1.15)) - 0.12 * x) * (1 + 0.35 * drift)
        phase += f0 / RATE
        pulse += (74 - 16 * x) / RATE
        tone = sum(math.sin(2 * math.pi * h * phase) / h ** 0.55 for h in range(1, 15) if h * f0 < 9000)
        rough = 0.30 + 0.70 * (0.5 + 0.5 * math.cos(2 * math.pi * pulse)) ** 1.6
        buzz.append((tone * 0.34 + dice.gauss(0, 0.42)) * rough)
    # The throat: resonances that glide from "o" to "a".
    out = [0.0] * n
    for start, end, width, gain in ((620, 940, 190, 1.0), (1080, 1480, 240, 0.95),
                                    (2350, 2600, 420, 0.42), (3700, 3600, 700, 0.16)):
        y1 = y2 = 0.0
        r = math.exp(-math.pi * width / RATE)
        for i in range(n):
            f = start + (end - start) * min(1, i / n * 2.2)
            y = (1 - r) * buzz[i] + 2 * r * math.cos(2 * math.pi * f / RATE) * y1 - r * r * y2
            y1, y2 = y, y1
            out[i] += gain * y
    for i in range(n):
        x = i / n
        out[i] *= min(1, i / (0.018 * RATE)) * (1 - x) ** 0.55 * min(1, (n - i) / (0.03 * RATE))
    top = max(abs(v) for v in out)
    return [v / top for v in out]


def main() -> None:
    quiet = [0.0] * int(0.13 * RATE)
    sound = croak(0.34, 345, 4) + quiet + [0.88 * v for v in croak(0.40, 322, 11)] + [0.0] * int(0.04 * RATE)
    # Soft clipping holds the peaks; the level stays well under full scale.
    data = b"".join(struct.pack("<h", int(32767 * 0.5 * math.tanh(1.5 * v))) for v in sound)
    with wave.open(str(OUT), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes(data)
    print(f"{OUT.name}: {len(sound) / RATE:.2f} s, {OUT.stat().st_size} bytes")


if __name__ == "__main__":
    main()
