from __future__ import annotations

import math
import random
import struct
import wave
from pathlib import Path


RATE = 22_050
OUTPUT = Path(__file__).resolve().parents[1] / "assets" / "audio"


def envelope(index: int, count: int, attack: float = 0.04, release: float = 0.25) -> float:
    t = index / max(1, count - 1)
    if t < attack:
        return t / max(attack, 0.001)
    if t > 1.0 - release:
        return max(0.0, (1.0 - t) / max(release, 0.001))
    return 1.0


def write_sound(name: str, duration: float, sample) -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    count = int(RATE * duration)
    frames = bytearray()
    for index in range(count):
        value = max(-1.0, min(1.0, sample(index, count)))
        frames.extend(struct.pack("<h", int(value * 32767)))
    with wave.open(str(OUTPUT / name), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(RATE)
        output.writeframes(frames)


def tone(freq: float, volume: float = 0.35):
    return lambda i, n: math.sin(2 * math.pi * freq * i / RATE) * volume * envelope(i, n)


def sweep(start: float, end: float, volume: float = 0.35, harmonic: float = 0.2):
    def sample(i: int, n: int) -> float:
        t = i / max(1, n - 1)
        frequency = start + (end - start) * t
        phase = 2 * math.pi * frequency * i / RATE
        return (
            math.sin(phase) + math.sin(phase * 2.01) * harmonic
        ) * volume * envelope(i, n)

    return sample


def explosion(seed: int = 7):
    rng = random.Random(seed)
    noise = [rng.uniform(-1.0, 1.0) for _ in range(int(RATE * 0.55))]

    def sample(i: int, n: int) -> float:
        t = i / max(1, n - 1)
        low = math.sin(2 * math.pi * (92 - 55 * t) * i / RATE)
        return (noise[i] * 0.55 + low * 0.65) * (1.0 - t) ** 2 * 0.68

    return sample


def chord(frequencies: tuple[float, ...], volume: float = 0.24):
    def sample(i: int, n: int) -> float:
        value = sum(math.sin(2 * math.pi * freq * i / RATE) for freq in frequencies)
        return value / len(frequencies) * volume * envelope(i, n, 0.05, 0.35)

    return sample


def main() -> None:
    write_sound("button.wav", 0.10, sweep(520, 760, 0.25))
    write_sound("player_shot.wav", 0.075, sweep(980, 560, 0.18, 0.12))
    write_sound("enemy_shot.wav", 0.11, sweep(280, 170, 0.20, 0.28))
    write_sound("hit.wav", 0.08, sweep(210, 90, 0.24, 0.35))
    write_sound("explosion.wav", 0.55, explosion())
    write_sound("pickup.wav", 0.32, sweep(440, 1120, 0.28, 0.30))
    write_sound("warning.wav", 0.72, chord((110, 165), 0.34))
    write_sound("laser.wav", 0.52, sweep(330, 1480, 0.33, 0.42))
    write_sound("victory.wav", 1.15, chord((392, 494, 587, 784), 0.30))
    write_sound("defeat.wav", 1.05, sweep(300, 88, 0.32, 0.25))
    print(f"Generated audio in {OUTPUT}")


if __name__ == "__main__":
    main()
