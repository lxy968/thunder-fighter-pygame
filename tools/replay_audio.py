"""Reconstruct game SFX at simulation time when rendering faster/slower than real time."""
from array import array
from pathlib import Path
import subprocess
import sys
import wave

from neon_sortie.assets import resource_path


def multiplex(target: Path, events: list[tuple[int, str, float]], frames: int):
    rate = 22050
    samples = [0.] * (frames * rate // 60)
    cache = {}
    for tick, name, gain in events:
        if name not in cache:
            with wave.open(str(resource_path(f"assets/audio/{name}.wav")), "rb") as sound:
                assert sound.getparams()[:3] == (1, 2, rate)
                data = array("h", sound.readframes(sound.getnframes()))
                if sys.byteorder != "little":
                    data.byteswap()
                cache[name] = data
        start = tick * rate // 60
        for i, val in enumerate(cache[name][:len(samples)-start], start):
            samples[i] += val * gain
    scale = 27500 / max(1, max(map(abs, samples)))
    mixed = array("h", (round(val * scale) for val in samples))
    if sys.byteorder != "little":
        mixed.byteswap()
    scratch = target / "drill-video.mp4"
    subprocess.run([
        "ffmpeg", "-loglevel", "error", "-y", "-i", str(scratch), "-f", "s16le",
        "-ar", str(rate), "-ac", "1", "-i", "pipe:0", "-c:v", "copy", "-c:a", "aac",
        "-b:a", "96k", "-movflags", "+faststart", str(target / "drill.mp4")
    ], input=mixed.tobytes(), check=True)
