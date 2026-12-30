from __future__ import annotations

import sys
from pathlib import Path

import pygame


def resource_path(relative: str) -> Path:
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    return root / relative


class AssetBank:
    def __init__(self) -> None:
        self._originals: dict[str, pygame.Surface] = {}
        self._scaled: dict[tuple[str, int, int], pygame.Surface] = {}
        self._fonts: dict[tuple[int, bool], pygame.font.Font] = {}
        self._display = {}
        for path in resource_path("assets/flight").glob("*.png"):
            image = pygame.image.load(str(path)).convert_alpha()
            if path.stem in ("scout", "weaver", "hunter", "elite", "cruiser"):
                image = pygame.transform.rotate(image, 180)
            self._originals[path.name] = image

    def sprite(self, name: str, size: tuple[int, int]) -> pygame.Surface:
        key = (name, size[0], size[1])
        if key not in self._scaled:
            original = self._originals[name]
            self._scaled[key] = pygame.transform.smoothscale(original, size)
        return self._scaled[key]

    def font(self, size: int, bold: bool = False) -> pygame.font.Font:
        key = (size, bold)
        if key not in self._fonts:
            face = "heavy" if bold else "medium"
            path = resource_path(f"assets/fonts/{face}.ttf")
            self._fonts[key] = pygame.font.Font(str(path), size)
        return self._fonts[key]

    def display(self, size):
        if size not in self._display:
            path = resource_path("assets/fonts/BarlowCondensed-BoldItalic.ttf")
            self._display[size] = pygame.font.Font(str(path), size)
        return self._display[size]


class SoundBank:
    def __init__(self) -> None:
        self.enabled = pygame.mixer.get_init() is not None
        self.volume = 0.72
        self.sounds: dict[str, pygame.mixer.Sound] = {}
        if not self.enabled:
            return
        audio_dir = resource_path("assets/audio")
        for path in audio_dir.glob("*.wav"):
            try:
                self.sounds[path.stem] = pygame.mixer.Sound(str(path))
            except pygame.error:
                pass

    def play(self, name: str, volume: float = 1.0) -> None:
        if not self.enabled or name not in self.sounds:
            return
        sound = self.sounds[name]
        sound.set_volume(max(0.0, min(1.0, self.volume * volume)))
        sound.play()

    def set_volume(self, value: float) -> None:
        self.volume = max(0.0, min(1.0, value))
