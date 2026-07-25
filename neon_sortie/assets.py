from __future__ import annotations

import os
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
        self._icons: dict[tuple[str, tuple[int, int, int], int], pygame.Surface] = {}
        ship_dir = resource_path("assets/ships")
        for path in ship_dir.glob("*.png"):
            self._originals[path.name] = pygame.image.load(str(path)).convert_alpha()

    def sprite(self, name: str, size: tuple[int, int]) -> pygame.Surface:
        key = (name, size[0], size[1])
        if key not in self._scaled:
            original = self._originals[name]
            self._scaled[key] = pygame.transform.smoothscale(original, size)
        return self._scaled[key]

    def font(self, size: int, bold: bool = False) -> pygame.font.Font:
        key = (size, bold)
        if key not in self._fonts:
            font_root = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
            candidates = (
                ("msyhbd.ttc", "msyh.ttc", "simhei.ttf", "Dengb.ttf")
                if bold
                else ("msyh.ttc", "msyhl.ttc", "simhei.ttf", "Deng.ttf")
            )
            font_path = next(
                (font_root / name for name in candidates if (font_root / name).exists()),
                None,
            )
            self._fonts[key] = pygame.font.Font(str(font_path) if font_path else None, size)
            if bold and font_path is None:
                self._fonts[key].set_bold(True)
        return self._fonts[key]

    def skill_icon(
        self,
        kind: str,
        color: tuple[int, int, int],
        size: int,
    ) -> pygame.Surface:
        key = (kind, color, size)
        if key in self._icons:
            return self._icons[key]

        surface = pygame.Surface((size, size), pygame.SRCALPHA)
        center = pygame.Vector2(size / 2, size / 2)
        radius = size // 2 - 3
        dark = tuple(max(5, int(channel * 0.14)) for channel in color)
        pygame.draw.circle(surface, (*dark, 248), center, radius)
        pygame.draw.circle(surface, (*color, 230), center, radius, max(3, size // 18))
        glyph = tuple(min(255, int(channel * 0.35 + 170)) for channel in color)
        line = max(3, size // 16)
        c = int(size / 2)
        scale = size / 96

        if kind == "interceptor":
            pygame.draw.circle(surface, glyph, center, int(21 * scale), line)
            pygame.draw.line(surface, glyph, (c, int(20 * scale)), (c, int(76 * scale)), line)
            pygame.draw.line(surface, glyph, (int(20 * scale), c), (int(76 * scale), c), line)
        elif kind == "laser":
            points = [
                (c, int(17 * scale)),
                (int(59 * scale), int(68 * scale)),
                (int(53 * scale), int(78 * scale)),
                (int(43 * scale), int(78 * scale)),
                (int(37 * scale), int(68 * scale)),
            ]
            pygame.draw.polygon(surface, glyph, points)
            pygame.draw.line(surface, (245, 255, 255), (c, int(24 * scale)), (c, int(69 * scale)), line)
        elif kind == "overdrive":
            for offset, height in ((-22, 35), (0, 45), (22, 35)):
                x = int(c + offset * scale)
                pygame.draw.line(
                    surface,
                    glyph,
                    (x, int((72 - height) * scale)),
                    (x, int(72 * scale)),
                    line + 2,
                )
                pygame.draw.polygon(
                    surface,
                    glyph,
                    [
                        (x - int(7 * scale), int((72 - height) * scale)),
                        (x + int(7 * scale), int((72 - height) * scale)),
                        (x, int((59 - height) * scale)),
                    ],
                )
        elif kind == "support":
            for offset in (-18, 18):
                x = int(c + offset * scale)
                pygame.draw.polygon(
                    surface,
                    glyph,
                    [
                        (x, int(23 * scale)),
                        (x - int(16 * scale), int(66 * scale)),
                        (x, int(58 * scale)),
                        (x + int(16 * scale), int(66 * scale)),
                    ],
                )
        elif kind == "invulnerable":
            points = []
            for angle in range(0, 360, 60):
                vector = pygame.Vector2(0, -30 * scale).rotate(angle)
                points.append((c + vector.x, c + vector.y))
            pygame.draw.polygon(surface, glyph, points, line)
            pygame.draw.circle(surface, glyph, center, int(9 * scale))
        elif kind == "repair":
            width = int(14 * scale)
            length = int(58 * scale)
            pygame.draw.rect(surface, glyph, (c - width // 2, c - length // 2, width, length), border_radius=2)
            pygame.draw.rect(surface, glyph, (c - length // 2, c - width // 2, length, width), border_radius=2)

        self._icons[key] = surface
        return surface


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
