from __future__ import annotations

import ctypes
import json
import math
import os
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import pygame

from .assets import AssetBank, SoundBank
from . import arcade
from .presentation import laser_column, ring
from .balance import (
    AIRCRAFT,
    BOSS_TIME,
    ELITE_TIMES,
    ENEMIES,
    TACTICAL_SKILLS,
    WAVES,
    AircraftSpec,
    WaveSpec,
    active_wave,
    difficulty_at,
    laser_boss_damage_cap,
    laser_tick_power,
    laser_upgrade_multiplier,
    mixed_enemy_id,
)
from .entities import (
    HEIGHT,
    WIDTH,
    Boss,
    Bullet,
    Enemy,
    FloatingText,
    Particle,
    Pickup,
    Wingman,
    circles_overlap,
)


FPS = 60
NAVY = (5, 11, 28)
CARD = (10, 20, 42)
CYAN = (46, 210, 255)
WHITE = (240, 248, 255)
MUTED = (140, 166, 195)
RED = (255, 50, 36)
GREEN = (46, 232, 146)


@dataclass
class Toast:
    text: str = ""
    remaining: float = 0.0


@dataclass
class WarningState:
    kind: str = ""
    remaining: float = 0.0
    duration: float = 0.0


class PlayerState:
    def __init__(self, spec: AircraftSpec) -> None:
        self.spec = spec
        self.pos = pygame.Vector2(WIDTH / 2, HEIGHT - 72)
        self.health = float(spec.max_health)
        self.speed_level = 0
        self.projectile_level = 0
        self.damage_level = 0
        self.shield_remaining = 0.0
        self.hit_invulnerability = 0.0
        self.flash_remaining = 0.0
        self.fire_timer = 0.0
        self.main_cooldown = 0.0
        self.main_active = 0.0
        self.tactical_cooldown = 0.0
        self.tactical_active = 0.0
        self.laser_tick_timer = 0.0
        self.laser_boss_applied = 0.0
        self.dragging = False
        self.drag_offset = pygame.Vector2()
        self.focus = False
        self.grazes = 0
        self.charge = 0
        self.surge = 0.0
        self.mods = [0, 0, 0]
        self.missile_timer = 0.0
        self.old_pos = self.pos.copy()

    @property
    def core_radius(self) -> int:
        return 7 if self.focus else 14

    @property
    def health_normalized(self) -> float:
        return max(0.0, self.health / self.spec.max_health)

    @property
    def damage_upgrade_multiplier(self) -> float:
        return 1.0 + self.damage_level * 0.12 + self.mods[0] * 0.08

    @property
    def move_multiplier(self) -> float:
        return 1.0 + self.speed_level * 0.09

    @property
    def projectile_count(self) -> int:
        return 1 + self.projectile_level + self.mods[0] + (2 if self.surge > 0 else 0)

    @property
    def main_ready(self) -> bool:
        return self.main_cooldown <= 0

    @property
    def tactical_ready(self) -> bool:
        return self.tactical_cooldown <= 0

    def update_timers(self, dt: float) -> None:
        self.surge = max(0.0, self.surge - dt)
        self.missile_timer = max(0.0, self.missile_timer - dt)
        self.main_cooldown = max(0.0, self.main_cooldown - dt)
        self.main_active = max(0.0, self.main_active - dt)
        self.tactical_cooldown = max(0.0, self.tactical_cooldown - dt)
        self.tactical_active = max(0.0, self.tactical_active - dt)
        self.shield_remaining = max(0.0, self.shield_remaining - dt)
        self.hit_invulnerability = max(0.0, self.hit_invulnerability - dt)
        self.flash_remaining = max(0.0, self.flash_remaining - dt)

    def fire(self, dt: float) -> list[Bullet]:
        self.fire_timer -= dt
        if self.fire_timer > 0:
            return []
        overdrive = self.spec.skill_type == "overdrive" and self.main_active > 0
        self.fire_timer = 0.14 / (1.4 if overdrive else 1.0) / (1.5 if self.surge else 1.0)
        count = self.projectile_count
        spread = 4.0 if self.focus else min(32, 7 * (count - 1))
        damage = (
            11.0 * self.spec.damage_multiplier * self.damage_upgrade_multiplier * (1.25 if overdrive else 1.0)
        )
        bullets: list[Bullet] = []
        for index in range(count):
            angle = 0.0 if count == 1 else -spread / 2 + spread * index / (count - 1)
            direction = pygame.Vector2(0, -1).rotate(angle)
            side = 0.0 if count == 1 else (index - (count - 1) / 2) * 9
            bullets.append(
                Bullet(
                    self.pos + pygame.Vector2(side, -30),
                    direction * 850,
                    damage,
                    True,
                    5,
                    (255, 195, 71) if self.surge else CYAN,
                )
            )
        if self.mods[1] and self.missile_timer <= 0:
            self.missile_timer = 1.2 / self.mods[1]
            for side in (-1, 1):
                bullets.append(
                    Bullet(
                        self.pos + (side * 28, 0),
                        pygame.Vector2(side * 380, -410),
                        32,
                        True,
                        6,
                        (255, 184, 80),
                        homing=True,
                    )
                )
        return bullets


class NeonSortieApp:
    def __init__(
        self,
        *,
        seed: int = 20260725,
        headless: bool = False,
        save_enabled: bool = True,
    ) -> None:
        if headless:
            os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
            os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
        pygame.mixer.pre_init(22_050, -16, 1, 256)
        pygame.init()
        pygame.display.set_caption("雷霆战机 · 黑曜星环")
        flags = 0 if headless else pygame.RESIZABLE
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT), flags)
        self.canvas = pygame.Surface((WIDTH, HEIGHT)).convert()
        self.clock = pygame.time.Clock()
        self.assets = AssetBank()
        self.sounds = SoundBank()
        self.rng = random.Random(seed)
        self.save_enabled = save_enabled
        self.running = True
        self.state = "menu"
        self.selected_aircraft = 0
        self.selected_tactical = 0
        self.selected_intensity = 1
        self.player: PlayerState | None = None
        self.score = 0
        self.high_score = self._load_high_score()
        self.elapsed = 0.0
        self.result_victory = False
        self.breakup_age = 0.0
        self.toast = Toast()
        self.warning = WarningState()
        self.shake_remaining = 0.0
        self.shake_strength = 0.0
        self.boss: Boss | None = None
        self.boss_sequence_started = False
        self.boss_spawn_delay = 0.0
        self.pressure_warning_shown = False
        self.next_spawn_time = 0.25
        self.current_wave_index = -1
        self.spawned_in_wave = 0
        self.next_elite_index = 0
        self.enemies: list[Enemy] = []
        self.player_bullets: list[Bullet] = []
        self.enemy_bullets: list[Bullet] = []
        self.pickups: list[Pickup] = []
        self.particles: list[Particle] = []
        self.floating_texts: list[FloatingText] = []
        self.wingmen: list[Wingman] = []
        self.kills_since_drop = 0
        self.seconds_since_drop = 0.0
        self.last_drop = ""
        self.shield_drop_cooldown = 0.0
        self.drag_capture_radius = 58.0
        self.q_poll_latched = False
        self.space_poll_latched = False
        self.window_focused = True
        self._viewport = pygame.Rect(0, 0, WIDTH, HEIGHT)
        self.stars = self._create_stars()
        self.hangar = arcade.Hangar(self)
        self.practice = False
        self.world = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.seconds = 0.0
        self.laser = laser_column(HEIGHT)
        self.fx_rng = random.Random(seed + 37)
        self.camera_seed = seed + 73
        self.destroyed = 0
        self.best_streak = 0
        self.new_record = False
        self.streak = 0
        self.streak_time = 0.0
        self.impact_rings: list[tuple[pygame.Vector2, tuple[int, int, int], float, float, float]] = []

    def _create_stars(self) -> list[list[float]]:
        stars: list[list[float]] = []
        for _ in range(230):
            layer = self.rng.randrange(3)
            stars.append(
                [
                    self.rng.uniform(0, WIDTH),
                    self.rng.uniform(0, HEIGHT),
                    (55, 105, 175)[layer],
                    (1.0, 1.5, 2.1)[layer],
                    float(layer),
                ]
            )
        return stars

    def _save_path(self) -> Path:
        root = Path(os.environ.get("APPDATA", Path.home())) / "NeonSortiePython"
        return root / "save.json"

    def _load_high_score(self) -> int:
        if not self.save_enabled:
            return 0
        try:
            data = json.loads(self._save_path().read_text(encoding="utf-8"))
            return max(0, int(data.get("high_score", 0)))
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            return 0

    def _save_high_score(self) -> None:
        if not self.save_enabled:
            return
        try:
            path = self._save_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps({"high_score": self.high_score}, ensure_ascii=False),
                encoding="utf-8",
            )
        except OSError:
            pass

    def run(
        self,
        *,
        max_frames: int | None = None,
        fixed_dt: float | None = None,
        frame_callback: Callable[[NeonSortieApp, int], None] | None = None,
    ) -> int:
        frame = 0
        while self.running and (max_frames is None or frame < max_frames):
            dt = fixed_dt if fixed_dt is not None else min(0.033, self.clock.tick(FPS) / 1000.0)
            if fixed_dt is not None:
                self.clock.tick(FPS)
            self.handle_events()
            self.update(dt)
            self.draw()
            if frame_callback:
                frame_callback(self, frame)
            frame += 1
        return 0

    def close(self) -> None:
        self.running = False
        pygame.quit()

    def handle_events(self) -> None:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == pygame.KEYDOWN:
                self._handle_key_down(event)
            elif event.type == pygame.KEYUP:
                if self._is_tactical_key_event(event):
                    self.q_poll_latched = False
                if getattr(event, "key", None) == pygame.K_SPACE:
                    self.space_poll_latched = False
            elif event.type == pygame.TEXTINPUT:
                if (
                    self.state == "playing"
                    and not self.q_poll_latched
                    and "q" in str(getattr(event, "text", "")).casefold()
                ):
                    self.q_poll_latched = True
                    self.request_tactical_skill()
            elif event.type == pygame.MOUSEBUTTONDOWN:
                self._handle_mouse_down(event.button, self.logical_mouse(event.pos))
            elif event.type == pygame.MOUSEBUTTONUP:
                if event.button == 1 and self.player:
                    self.player.dragging = False
            elif event.type == getattr(pygame, "WINDOWFOCUSLOST", -1):
                self.window_focused = False
                if self.player:
                    self.player.dragging = False
                if self.state == "playing":
                    self.state = "paused"
            elif event.type == getattr(pygame, "WINDOWFOCUSGAINED", -1):
                self.window_focused = True

    @staticmethod
    def _is_tactical_key_event(event: pygame.event.Event) -> bool:
        key = getattr(event, "key", None)
        unicode_value = str(getattr(event, "unicode", "") or "").casefold()
        scancode = getattr(event, "scancode", None)
        return key == pygame.K_q or unicode_value == "q" or scancode == getattr(pygame, "KSCAN_Q", 20)

    def _handle_key_down(self, event: pygame.event.Event) -> None:
        key = getattr(event, "key", None)
        tactical_requested = self._is_tactical_key_event(event)
        if self.state in ("menu", "selection") and key == pygame.K_b:
            self.start_run(practice=True)
            return
        if self.state == "upgrade":
            if key in (pygame.K_1, pygame.K_2, pygame.K_3):
                self._fit_module(key - pygame.K_1)
            return
        if self.state == "menu":
            if key in (pygame.K_RETURN, pygame.K_SPACE):
                self._button_sound()
                self.state = "selection"
            elif key == pygame.K_ESCAPE:
                self.running = False
        elif self.state == "selection":
            if key == pygame.K_ESCAPE:
                self._button_sound()
                self.state = "menu"
            elif key in (pygame.K_RETURN, pygame.K_SPACE):
                self._button_sound()
                self.start_run()
                self.space_poll_latched = key == pygame.K_SPACE
            elif key == pygame.K_LEFT:
                self.selected_aircraft = (self.selected_aircraft - 1) % len(AIRCRAFT)
            elif key == pygame.K_RIGHT:
                self.selected_aircraft = (self.selected_aircraft + 1) % len(AIRCRAFT)
            elif key in (pygame.K_1, pygame.K_2, pygame.K_3):
                self.selected_tactical = key - pygame.K_1
            elif key in (pygame.K_UP, pygame.K_DOWN):
                delta = 1 if key == pygame.K_UP else -1
                self.selected_intensity = (self.selected_intensity + delta) % len(
                    TACTICAL_SKILLS[self.selected_tactical].tiers
                )
        elif self.state == "playing":
            if key == pygame.K_ESCAPE:
                if self.player:
                    self.player.dragging = False
                self.state = "paused"
            elif key == pygame.K_SPACE:
                self.space_poll_latched = True
                self.request_main_skill()
            elif tactical_requested:
                self.q_poll_latched = True
                self.request_tactical_skill()
        elif self.state == "paused":
            if key == pygame.K_ESCAPE and self.window_focused:
                self.state = "playing"
        elif self.state == "result":
            if key in (pygame.K_RETURN, pygame.K_SPACE):
                self.start_run(practice=self.practice)
                self.space_poll_latched = key == pygame.K_SPACE
            elif key == pygame.K_ESCAPE:
                self.state = "menu"

    def _poll_skill_keys(self) -> None:
        if self.state != "playing":
            self.q_poll_latched = False
            self.space_poll_latched = False
            return
        pressed = pygame.key.get_pressed()
        q_down = bool(pressed[pygame.K_q]) or (self.window_focused and self._windows_virtual_key_down(0x51))
        space_down = bool(pressed[pygame.K_SPACE]) or (
            self.window_focused and self._windows_virtual_key_down(0x20)
        )
        self._apply_polled_skill_state(q_down, space_down)

    @staticmethod
    def _windows_virtual_key_down(virtual_key: int) -> bool:
        if os.name != "nt":
            return False
        try:
            return bool(ctypes.windll.user32.GetAsyncKeyState(virtual_key) & 0x8000)
        except (AttributeError, OSError):
            return False

    def _apply_polled_skill_state(self, q_down: bool, space_down: bool) -> None:
        if q_down and not self.q_poll_latched:
            self.q_poll_latched = True
            self.request_tactical_skill()
        elif not q_down:
            self.q_poll_latched = False

        if space_down and not self.space_poll_latched:
            self.space_poll_latched = True
            self.request_main_skill()
        elif not space_down:
            self.space_poll_latched = False

    def _handle_mouse_down(self, button: int, pos: pygame.Vector2) -> None:
        if self.state == "menu" and button == 1:
            if arcade.START.collidepoint(pos):
                self._button_sound()
                self.state = "selection"
            elif arcade.DRILL.collidepoint(pos):
                self.start_run(practice=True)
            elif arcade.EXIT.collidepoint(pos):
                self.running = False
        elif self.state == "upgrade" and button == 1:
            for i, rect in enumerate(arcade.CHOICES):
                if rect.collidepoint(pos):
                    self._fit_module(i)
                    return
        elif self.state == "selection" and button == 1:
            if arcade.PRACTICE.collidepoint(pos):
                self.start_run(practice=True)
                return
            for index in range(3):
                if arcade.PLANES[index].collidepoint(pos):
                    self.selected_aircraft = index
                    self._button_sound()
                    return
                if arcade.TACTICS[index].collidepoint(pos):
                    self.selected_tactical = index
                    self._button_sound()
                    return
                if arcade.TIERS[index].collidepoint(pos):
                    self.selected_intensity = index
                    self._button_sound()
                    return
            if arcade.LAUNCH.collidepoint(pos):
                self._button_sound()
                self.start_run()
            elif arcade.BACK.collidepoint(pos):
                self._button_sound()
                self.state = "menu"
        elif self.state == "playing":
            if button == 1:
                if arcade.PAUSE.collidepoint(pos):
                    if self.player:
                        self.player.dragging = False
                    self._button_sound()
                    self.state = "paused"
                elif self.player and self.player.pos.distance_to(pos) <= self.drag_capture_radius:
                    self.player.dragging = True
                    self.player.drag_offset = self.player.pos - pos
                elif arcade.CONTROLS[0].collidepoint(pos):
                    self.request_tactical_skill()
                elif arcade.CONTROLS[1].collidepoint(pos):
                    self.request_main_skill()
            elif button == 2:
                self.request_tactical_skill()
            elif button == 3:
                self.request_main_skill()
        elif self.state == "paused" and self.window_focused and button == 1:
            if pygame.Rect(480, 330, 320, 64).collidepoint(pos):
                self._button_sound()
                self.state = "playing"
            elif pygame.Rect(480, 414, 320, 64).collidepoint(pos):
                self._button_sound()
                self.start_run(practice=self.practice)
            elif pygame.Rect(480, 498, 320, 64).collidepoint(pos):
                self._button_sound()
                self.state = "menu"
            elif pygame.Rect(480, 604, 320, 24).collidepoint(pos):
                self.sounds.set_volume((pos.x - 480) / 320)
        elif self.state == "result" and button == 1:
            if arcade.RETRY.collidepoint(pos):
                self._button_sound()
                self.start_run(practice=self.practice)
            elif arcade.LEAVE.collidepoint(pos):
                self._button_sound()
                self.state = "menu"

    def logical_mouse(self, screen_pos: tuple[int, int] | None = None) -> pygame.Vector2:
        if screen_pos is None:
            screen_pos = pygame.mouse.get_pos()
        if self._viewport.width <= 0 or self._viewport.height <= 0:
            return pygame.Vector2()
        x = (screen_pos[0] - self._viewport.x) * WIDTH / self._viewport.width
        y = (screen_pos[1] - self._viewport.y) * HEIGHT / self._viewport.height
        return pygame.Vector2(x, y)

    def start_run(self, *, practice: bool = False) -> None:
        self.practice = practice
        self.state = "playing"
        self.player = PlayerState(AIRCRAFT[self.selected_aircraft])
        self.score = 0
        self.elapsed = 0.0
        self.result_victory = False
        self.breakup_age = 0.0
        self.warning = WarningState()
        self.toast = Toast()
        self.boss = None
        self.boss_sequence_started = False
        self.boss_spawn_delay = 0.0
        self.pressure_warning_shown = False
        self.next_spawn_time = 0.25
        self.current_wave_index = -1
        self.spawned_in_wave = 0
        self.next_elite_index = 0
        self.enemies.clear()
        self.player_bullets.clear()
        self.enemy_bullets.clear()
        self.pickups.clear()
        self.particles.clear()
        self.floating_texts.clear()
        self.wingmen.clear()
        self.destroyed = 0
        self.best_streak = 0
        self.new_record = False
        self.streak = 0
        self.streak_time = 0.0
        self.impact_rings.clear()
        self.shake_remaining = 0.0
        self.kills_since_drop = 0
        self.seconds_since_drop = 0.0
        self.last_drop = ""
        self.shield_drop_cooldown = 0.0
        self.q_poll_latched = False
        self.space_poll_latched = False

        if practice:
            self.player.projectile_level = 2
            self.player.damage_level = 3
            self.player.speed_level = 1
            self._begin_boss_sequence()
            self.boss_spawn_delay = 0.75
            self.warning.remaining = 0.75
            self.warning.duration = 0.75

    def _fit_module(self, index: int) -> None:
        if not self.player or self.state != "upgrade" or not self.window_focused:
            return
        self.player.mods[index] += 1
        if index == 2:
            self.player.health = min(self.player.spec.max_health, self.player.health + 30)
        self.player.hit_invulnerability = max(0.8, self.player.hit_invulnerability)
        self.sounds.play("pickup", 0.75)
        self.show_toast(f"已装配  /  {arcade.MODULES[index][0]}  Lv.{self.player.mods[index]}")
        self.state = "playing"

    def update(self, dt: float) -> None:
        if self.state in ("paused", "upgrade"):
            return
        self.seconds += dt
        if self.state == "breakup":
            self._update_breakup(dt)
            return
        if self.state == "result":
            return
        self._update_stars(dt)
        if self.state != "playing" or self.player is None:
            return

        self._poll_skill_keys()
        self.elapsed += dt
        self.streak_time = max(0.0, self.streak_time - dt)
        if self.streak_time <= 0:
            self.streak = 0
        self.player.update_timers(dt)
        self.toast.remaining = max(0.0, self.toast.remaining - dt)
        self.warning.remaining = max(0.0, self.warning.remaining - dt)
        self.shake_remaining = max(0.0, self.shake_remaining - dt)
        self.seconds_since_drop += dt
        self.shield_drop_cooldown = max(0.0, self.shield_drop_cooldown - dt)

        if not self.practice and not self.pressure_warning_shown and 97.0 <= self.elapsed < BOSS_TIME:
            self.pressure_warning_shown = True
            self.show_warning("wave", 3.0)
            self.sounds.play("warning", 0.9)

        if not self.boss_sequence_started and self.elapsed >= BOSS_TIME:
            self._begin_boss_sequence()

        self._update_player_movement(dt)
        new_shots = self.player.fire(dt)
        if new_shots:
            self.player_bullets.extend(new_shots)
            self.sounds.play("player_shot", 0.18)

        self._update_skills(dt)
        if self.state != "playing":
            return
        self._update_spawning(dt)
        self._update_entities(dt)
        self._handle_collisions()
        self._update_effects(dt)

        if self.player.health <= 0 and self.state == "playing":
            self.finish_run(False)
        elif self.state == "playing" and not self.boss_sequence_started:
            tier = sum(self.player.mods)
            if tier < len(arcade.THRESHOLDS) and self.destroyed >= arcade.THRESHOLDS[tier]:
                self.player.dragging = False
                self.state = "upgrade"
                self.sounds.play("pickup", 0.6)

    def _update_stars(self, dt: float) -> None:
        speed_multiplier = 1.0 if self.state == "playing" else 0.45
        for star in self.stars:
            star[1] += star[2] * dt * speed_multiplier
            if star[1] > HEIGHT + 10:
                star[0] = self.fx_rng.uniform(0, WIDTH)
                star[1] = -10

    def _update_player_movement(self, dt: float) -> None:
        assert self.player is not None
        self.player.old_pos = self.player.pos.copy()
        keys = pygame.key.get_pressed()
        self.player.focus = bool(keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT])
        if self.player.dragging:
            if not pygame.mouse.get_pressed(3)[0]:
                self.player.dragging = False
            else:
                target = self.logical_mouse() + self.player.drag_offset
                if self.player.focus:
                    self.player.pos.move_towards_ip(target, dt * self.player.spec.move_speed * 0.44)
                else:
                    self.player.pos.update(target)
        else:
            direction = pygame.Vector2(
                int(keys[pygame.K_d] or keys[pygame.K_RIGHT]) - int(keys[pygame.K_a] or keys[pygame.K_LEFT]),
                int(keys[pygame.K_s] or keys[pygame.K_DOWN]) - int(keys[pygame.K_w] or keys[pygame.K_UP]),
            )
            if direction.length_squared() > 1:
                direction = direction.normalize()
            self.player.pos += (
                direction
                * self.player.spec.move_speed
                * self.player.move_multiplier
                * (0.44 if self.player.focus else 1.0)
                * dt
            )
        radius = self.player.spec.hit_radius
        self.player.pos.x = max(radius, min(WIDTH - radius, self.player.pos.x))
        self.player.pos.y = max(116, min(HEIGHT - radius, self.player.pos.y))

    def _update_skills(self, dt: float) -> None:
        assert self.player is not None
        if self.player.spec.skill_type != "laser" or self.player.main_active <= 0:
            return
        self.player.laser_tick_timer -= dt
        if self.player.laser_tick_timer > 0:
            return
        self.player.laser_tick_timer += 0.2
        active_elapsed = self.player.spec.skill_duration - self.player.main_active
        damage = (
            laser_tick_power(active_elapsed)
            * self.player.spec.damage_multiplier
            * laser_upgrade_multiplier(self.player.damage_upgrade_multiplier)
        )
        beam_half_width = 46
        for enemy in list(self.enemies):
            if (
                enemy.alive
                and enemy.pos.y < self.player.pos.y - 5
                and abs(enemy.pos.x - self.player.pos.x) <= beam_half_width + enemy.radius * 0.45
            ):
                killed = enemy.take_damage(damage * (0.85 if enemy.spec.elite else 1.0))
                if killed:
                    self._enemy_killed(enemy)
        if self.boss and self.boss.alive and not self.boss.entering:
            for side, hp in self.boss.pods.items():
                pos = self.boss.pod_position(side)
                if hp and pos.y < self.player.pos.y and abs(pos.x - self.player.pos.x) <= beam_half_width + 25:
                    self._damage_pod(side, damage)
        if (
            self.boss
            and self.boss.alive
            and not self.boss.entering
            and self.boss.pos.y < self.player.pos.y
            and abs(self.boss.pos.x - self.player.pos.x) <= beam_half_width + 72
        ):
            cap = laser_boss_damage_cap(self.boss.max_health)
            remaining = max(0.0, cap - self.player.laser_boss_applied)
            boss_damage = min(damage * 1.7, remaining)
            if boss_damage > 0:
                self.player.laser_boss_applied += boss_damage
                if self.boss.take_damage(boss_damage):
                    self._boss_defeated()

    def request_main_skill(self) -> bool:
        if self.state != "playing" or self.player is None:
            return False
        if not self.player.main_ready:
            self.show_toast(f"主技能冷却中：{self.player.main_cooldown:.1f} 秒")
            return False
        return self.activate_main_skill()

    def activate_main_skill(self) -> bool:
        if self.state != "playing" or self.player is None or not self.player.main_ready:
            return False
        player = self.player
        player.main_cooldown = player.spec.skill_cooldown
        if player.spec.skill_type == "interceptor":
            before = len(self.enemy_bullets)
            self.enemy_bullets = [
                bullet for bullet in self.enemy_bullets if bullet.pos.distance_to(player.pos) > 230
            ]
            cleared = before - len(self.enemy_bullets)
            self._radial_particles(player.pos, player.spec.primary, 34, 245)
            self.show_toast(f"拦截矩阵：清除 {cleared} 枚子弹" if cleared else "拦截矩阵已展开")
        elif player.spec.skill_type == "laser":
            player.main_active = player.spec.skill_duration
            player.laser_tick_timer = 0.0
            player.laser_boss_applied = 0.0
            self._radial_particles(player.pos, player.spec.primary, 18, 120)
            self.show_toast("技能启动：聚能激光")
            self.sounds.play("laser", 0.75)
        else:
            player.main_active = player.spec.skill_duration
            self._radial_particles(player.pos, player.spec.primary, 24, 150)
            self.show_toast("技能启动：火力过载")
        self.sounds.play("pickup", 0.55)
        self.add_shake(5, 0.14)
        return True

    def request_tactical_skill(self) -> bool:
        if self.state != "playing" or self.player is None:
            return False
        if not self.player.tactical_ready:
            self.show_toast(f"子技能冷却中：{self.player.tactical_cooldown:.1f} 秒")
            return False
        return self.activate_tactical_skill()

    def activate_tactical_skill(self) -> bool:
        if self.state != "playing" or self.player is None or not self.player.tactical_ready:
            return False
        tactical = TACTICAL_SKILLS[self.selected_tactical]
        tier = tactical.tiers[self.selected_intensity]
        if tactical.skill_type == "repair" and self.player.health >= self.player.spec.max_health - 0.01:
            self.show_toast("机体耐久已满")
            return False

        if tactical.skill_type == "support":
            self.wingmen = [
                Wingman(
                    -1,
                    tier.strength,
                    self.player.pos + pygame.Vector2(-74, 34),
                ),
                Wingman(
                    1,
                    tier.strength,
                    self.player.pos + pygame.Vector2(74, 34),
                ),
            ]
            self.player.tactical_active = tier.strength
        elif tactical.skill_type == "invulnerable":
            self.player.tactical_active = tier.strength
        else:
            self.player.health = min(
                self.player.spec.max_health,
                self.player.health + self.player.spec.max_health * tier.strength,
            )
            self.player.tactical_active = 0.0
        self.player.tactical_cooldown = tier.cooldown
        self._radial_particles(self.player.pos, tactical.color, 26, 145)
        self.show_toast(f"战术技能：{tactical.name}（{tier.name}）")
        self.sounds.play("pickup", 0.62)
        return True

    def _begin_boss_sequence(self) -> None:
        self.boss_sequence_started = True
        self.boss_spawn_delay = 2.0
        self.enemies.clear()
        self.enemy_bullets.clear()
        self.show_warning("boss", 2.0)
        self.sounds.play("warning", 1.0)

    def _update_spawning(self, dt: float) -> None:
        if self.boss_sequence_started:
            if self.boss is None and self.boss_spawn_delay > 0:
                self.boss_spawn_delay -= dt
                if self.boss_spawn_delay <= 0:
                    self.boss = Boss(practice=self.practice)
            return

        snapshot = difficulty_at(self.elapsed)
        if self.next_elite_index < len(ELITE_TIMES):
            active_elites = sum(enemy.spec.elite and enemy.alive for enemy in self.enemies)
            if (
                self.elapsed >= ELITE_TIMES[self.next_elite_index]
                and active_elites < snapshot.max_elite_enemies
            ):
                self._spawn_enemy("elite", self.rng.uniform(80, WIDTH - 80), -65)
                self.next_elite_index += 1

        if self.elapsed < self.next_spawn_time:
            return
        wave = active_wave(self.elapsed)
        if wave is None:
            self.next_spawn_time = self.elapsed + snapshot.spawn_interval
            return
        wave_index = WAVES.index(wave)
        if wave_index != self.current_wave_index:
            self.current_wave_index = wave_index
            self.spawned_in_wave = 0

        active_normal = sum(not enemy.spec.elite and enemy.alive for enemy in self.enemies)
        active_elites = sum(enemy.spec.elite and enemy.alive for enemy in self.enemies)
        if active_elites < snapshot.max_elite_enemies and self.rng.random() < snapshot.elite_chance:
            self._spawn_enemy("elite", self.rng.uniform(80, WIDTH - 80), -65)
        elif active_normal < snapshot.max_normal_enemies and self.spawned_in_wave < wave.count:
            remaining_budget = snapshot.max_normal_enemies - active_normal
            remaining_wave = wave.count - self.spawned_in_wave
            group_size = max(1, min(wave.group_size, remaining_budget, remaining_wave))
            self.spawned_in_wave += self._spawn_formation(wave, group_size)

        # Pace each formation across its wave. Fast clears used to leave up to
        # twenty seconds of empty sky before the boss. Slower pilots keep the cap.
        cadence = min(wave.spacing, snapshot.spawn_interval)
        upcoming = self.elapsed + cadence * self.rng.uniform(0.9, 1.08)
        scheduled = wave.start + self.spawned_in_wave / wave.count * (wave.duration - 2.0)
        self.next_spawn_time = min(wave.start + wave.duration, max(upcoming, scheduled))

    def _spawn_formation(self, wave: WaveSpec, group_size: int) -> int:
        center_x = WIDTH / 2 if self.spawned_in_wave == 0 else self.rng.uniform(170, WIDTH - 170)
        if wave.formation == "alternating":
            center_x = 100 if self.spawned_in_wave % 2 == 0 else WIDTH - 100
        spawned = 0
        for index in range(group_size):
            enemy_id = wave.enemy_id
            if enemy_id == "mixed":
                enemy_id = mixed_enemy_id(self.elapsed, self.rng.random())
            centered = index - (group_size - 1) / 2
            spacing = 82 if wave.formation == "pair" else 68
            x = max(55, min(WIDTH - 55, center_x + centered * spacing))
            y_offset = -abs(centered) * 28 if wave.formation == "v" else index * -10
            self._spawn_enemy(enemy_id, x, -55 + y_offset)
            spawned += 1
        return spawned

    def _spawn_enemy(self, enemy_id: str, x: float, y: float) -> None:
        self.enemies.append(Enemy(ENEMIES[enemy_id], difficulty_at(self.elapsed), (x, y), self.rng))

    def _update_entities(self, dt: float) -> None:
        assert self.player is not None
        targets = [enemy.pos for enemy in self.enemies if enemy.alive]
        if self.boss and self.boss.alive and not self.boss.entering:
            targets.append(self.boss.pos)
            targets.extend(self.boss.pod_position(side) for side, hp in self.boss.pods.items() if hp)
        for bullet in self.player_bullets:
            bullet.track(dt, targets)
            bullet.update(dt)
        for bullet in self.enemy_bullets:
            bullet.update(dt)

        fired = False
        for enemy in self.enemies:
            new_bullets = enemy.update(dt, self.player.pos)
            if new_bullets:
                fired = True
                self.enemy_bullets.extend(new_bullets)
        if fired:
            self.sounds.play("enemy_shot", 0.14)

        if self.boss:
            boss_bullets, summon, phase = self.boss.update(dt, self.player.pos)
            if self.boss.just_locked:
                self.sounds.play("warning", 0.42)
            if self.boss.just_fired:
                self.sounds.play("laser", 0.6)
                self.add_shake(3, 0.09)
            if boss_bullets:
                self.enemy_bullets.extend(boss_bullets)
                self.sounds.play("enemy_shot", 0.28)
            if summon:
                self._spawn_enemy("scout", max(70, self.boss.pos.x - 90), 85)
                self._spawn_enemy("weaver", min(WIDTH - 70, self.boss.pos.x + 90), 85)
            if phase:
                self.enemy_bullets.clear()
                self.impact_rings.append((self.boss.pos.copy(), (255, 119, 82), 0.7, 0.7, 264))
                self.show_toast(f"阶段 0{phase}  /  {self.boss.TITLES[phase - 1]}")
                self.add_shake(7 + phase * 2, 0.22)

        new_wingman_bullets: list[Bullet] = []
        for wingman in self.wingmen:
            new_wingman_bullets.extend(wingman.update(dt, self.player.pos))
        self.player_bullets.extend(new_wingman_bullets)

        for pickup in self.pickups:
            pickup.update(dt)

        self.wingmen = [wingman for wingman in self.wingmen if wingman.remaining > 0]
        self.enemies = [enemy for enemy in self.enemies if enemy.alive]
        self.player_bullets = [bullet for bullet in self.player_bullets if bullet.alive]
        self.enemy_bullets = [bullet for bullet in self.enemy_bullets if bullet.alive]
        self.pickups = [pickup for pickup in self.pickups if pickup.alive]

    def _damage_pod(self, side: int, damage: float) -> None:
        assert self.boss
        pos = self.boss.pod_position(side)
        if self.boss.damage_pod(side, damage):
            self._explosion(pos, (255, 168, 80), 32)
            self.impact_rings.append((pos, (255, 150, 64), 0.52, 0.52, 98))
            self.score += 750
            self.sounds.play("explosion", 0.65)
            self.add_shake(6, 0.14)
            self.show_toast(("左" if side < 0 else "右") + "舷轨道炮摧毁  +750")
        else:
            self._hit_particles(pos + (0, 22), (255, 180, 74), 4)

    def _graze(self) -> None:
        player = self.player
        assert player
        player.grazes += 1
        self.score += 50
        if player.mods[2]:
            player.health = min(player.spec.max_health, player.health + 2 * player.mods[2])
        self.floating_texts.append(
            FloatingText(
                player.pos + (-66 if player.pos.x > WIDTH - 115 else 66, -31), "擦弹 +50", (255, 216, 123)
            )
        )
        self.impact_rings.append((player.pos.copy(), (255, 199, 90), 0.22, 0.22, 34))
        if player.surge <= 0:
            player.charge += 1
            if player.charge == arcade.GRAZE_LIMIT:
                player.charge = 0
                player.surge = 4.0
                self.impact_rings.append((player.pos.copy(), (255, 210, 104), 0.45, 0.45, 130))
                self.sounds.play("pickup", 0.7)
                self.show_toast("雷暴齐射  /  弹道 +2   射速 +50%")

    def _incoming(self, bullet: Bullet) -> None:
        # Closest point of the relative trajectory catches fast shots and mouse drags.
        p = self.player
        assert p
        delta = bullet.pos - p.pos
        move = delta - (bullet.previous - p.old_pos)
        t = max(0.0, min(1.0, delta.dot(move) / move.length_squared())) if move else 0.0
        distance2 = (delta - t * move).length_squared()
        if distance2 <= (p.core_radius + bullet.radius) ** 2:
            bullet.alive = False
            self.damage_player(bullet.damage)
        elif not bullet.grazed and distance2 <= (34 + bullet.radius) ** 2:
            # Award only on exit: direct hits never also count as near misses.
            bullet.near = True
            if self._immune():
                bullet.grazed = True
        if (
            bullet.alive
            and bullet.near
            and not bullet.grazed
            and delta.length_squared() > (34 + bullet.radius) ** 2
        ):
            bullet.grazed = True
            if not self._immune():
                self._graze()

    def _handle_collisions(self) -> None:
        assert self.player is not None
        for bullet in self.player_bullets:
            if not bullet.alive:
                continue
            hit = False
            for enemy in self.enemies:
                if enemy.alive and circles_overlap(bullet.pos, bullet.radius, enemy.pos, enemy.radius):
                    bullet.alive = False
                    killed = enemy.take_damage(bullet.damage)
                    if killed:
                        self._enemy_killed(enemy)
                    else:
                        self._hit_particles(bullet.pos, CYAN, 4)
                    hit = True
                    break
            if not hit and self.boss and self.boss.alive and not self.boss.entering:
                for side, hp in self.boss.pods.items():
                    if hp and circles_overlap(bullet.pos, bullet.radius, self.boss.pod_position(side), 33):
                        bullet.alive = False
                        self._damage_pod(side, bullet.damage)
                        hit = True
                        break
            if hit:
                continue
            if (
                self.boss
                and self.boss.alive
                and not self.boss.entering
                and circles_overlap(bullet.pos, bullet.radius, self.boss.pos, self.boss.radius)
            ):
                bullet.alive = False
                self._hit_particles(bullet.pos, (255, 163, 92), 3)
                if self.boss.take_damage(bullet.damage):
                    self._boss_defeated()
                    return

        for bullet in self.enemy_bullets:
            if bullet.alive:
                self._incoming(bullet)
        if self.boss and self.boss.alive:
            if any(rail.hits(self.player.pos, self.player.core_radius) for rail in self.boss.rails):
                self.damage_player(20)
            for side, hp in self.boss.pods.items():
                if hp and circles_overlap(
                    self.player.pos, self.player.spec.hit_radius, self.boss.pod_position(side), 33
                ):
                    self.damage_player(22)

        for enemy in self.enemies:
            if enemy.alive and circles_overlap(
                enemy.pos,
                enemy.radius,
                self.player.pos,
                self.player.spec.hit_radius,
            ):
                enemy.alive = False
                self._explosion(enemy.pos, enemy.spec.color, 18 if enemy.spec.elite else 10)
                self.damage_player(enemy.spec.contact_damage)

        if (
            self.boss
            and self.boss.alive
            and not self.boss.entering
            and circles_overlap(
                self.boss.pos,
                self.boss.radius,
                self.player.pos,
                self.player.spec.hit_radius,
            )
        ):
            self.damage_player(35)

        for pickup in self.pickups:
            if pickup.alive and circles_overlap(pickup.pos, pickup.radius, self.player.pos, 34):
                pickup.alive = False
                self.apply_pickup(pickup.kind)

    def _immune(self) -> bool:
        assert self.player is not None
        return (
            self.player.hit_invulnerability > 0
            or self.player.shield_remaining > 0
            or (
                TACTICAL_SKILLS[self.selected_tactical].skill_type == "invulnerable"
                and self.player.tactical_active > 0
            )
        )

    def damage_player(self, damage: float) -> None:
        assert self.player is not None
        if self._immune():
            return
        self.player.health = max(0.0, self.player.health - max(0.0, damage))
        self.player.hit_invulnerability = 0.8
        self.player.flash_remaining = 0.8
        self.sounds.play("hit", 0.8)
        self.add_shake(9, 0.17)
        self.streak = 0
        self.streak_time = 0.0
        self.impact_rings.append((self.player.pos.copy(), (255, 95, 66), 0.35, 0.35, 64))

    def _enemy_killed(self, enemy: Enemy) -> None:
        self.score += enemy.spec.score
        self.destroyed += 1
        self.streak += 1
        self.best_streak = max(self.best_streak, self.streak)
        self.streak_time = 2.4
        self.floating_texts.append(FloatingText(enemy.pos + (0, -30), f"+{enemy.spec.score}", (255, 213, 142)))
        self.impact_rings.append(
            (enemy.pos.copy(), enemy.spec.color, 0.36, 0.36, 64 if enemy.spec.elite else 36)
        )
        self._explosion(enemy.pos, enemy.spec.color, 22 if enemy.spec.elite else 12)
        self.sounds.play("explosion", 0.28 if enemy.spec.elite else 0.13)
        self._try_drop(enemy.pos, enemy.spec.elite)

    def _boss_defeated(self) -> None:
        if not self.boss:
            return
        self.score += 10_000
        self.boss.rails.clear()
        self.enemy_bullets.clear()
        self.player_bullets.clear()
        self.enemies.clear()
        self.floating_texts.clear()
        self.toast.remaining = 0
        self.finish_run(True)
        self.state = "breakup"

    def _update_breakup(self, dt: float) -> None:
        # Flight time and score are already final. Only the effects clock runs.
        self.shake_remaining = max(0.0, self.shake_remaining - dt)
        self._update_effects(dt)
        for start, dx, dy in ((0.0, 134, 15), (0.16, -142, 8), (0.32, 48, -26), (0.48, 0, 0)):
            if self.breakup_age <= start < self.breakup_age + dt:
                center = self.boss.pos + (dx, dy)
                main = dx == 0
                self._radial_particles(center, (255, 132, 55), 115 if main else 32, 620 if main else 258)
                self._radial_particles(center, (255, 227, 148), 42 if main else 14, 360 if main else 156)
                self.impact_rings.append((center, (255, 201, 125), 0.7, 0.7, 488 if main else 112))
                self.add_shake(11 if main else 5, 0.27 if main else 0.13)
                self.sounds.play("explosion", 0.92 if main else 0.52)
        self.breakup_age += dt
        if self.breakup_age >= 1.63:
            self.state = "result"
            self.sounds.play("victory", 0.9)

    def _try_drop(self, pos: pygame.Vector2, elite: bool) -> None:
        assert self.player is not None
        self.kills_since_drop += 1
        pity = self.kills_since_drop >= 15 or self.seconds_since_drop >= 22
        time_boost = 1.0 + min(0.45, self.elapsed / BOSS_TIME * 0.45)
        chance = 0.38 if elite else 0.075 * time_boost
        if not pity and self.rng.random() >= chance:
            return

        permanent_only = pity
        choices: list[tuple[str, float]] = []
        if self.player.speed_level < 5:
            choices.append(("speed", 1.0))
        if self.player.projectile_level < 4:
            choices.append(("projectile", 1.15))
        if self.player.damage_level < 10:
            choices.append(("damage", 1.25))
        # Once all permanent upgrades are maxed, a pity drop can still heal.
        permanent_only = permanent_only and bool(choices)
        if not permanent_only and self.shield_drop_cooldown <= 0:
            shield_weight = 0.25 * (1.25 if self.player.health_normalized <= 0.32 else 1.0)
            choices.append(("shield", shield_weight))
        if not permanent_only and self.player.health < self.player.spec.max_health - 1:
            choices.append(("repair", 0.45))
        if not choices:
            return
        if len(choices) > 1:
            no_repeat = [item for item in choices if item[0] != self.last_drop]
            if no_repeat:
                choices = no_repeat
        total = sum(weight for _, weight in choices)
        roll = self.rng.random() * total
        selected = choices[-1][0]
        for kind, weight in choices:
            roll -= weight
            if roll <= 0:
                selected = kind
                break
        colors = {
            "speed": (51, 230, 255),
            "projectile": (90, 166, 255),
            "damage": (255, 90, 51),
            "shield": (145, 90, 255),
            "repair": (51, 255, 115),
        }
        self.pickups.append(Pickup(selected, pos.copy(), colors[selected]))
        self.last_drop = selected
        self.kills_since_drop = 0
        self.seconds_since_drop = 0.0

    def apply_pickup(self, kind: str) -> None:
        assert self.player is not None
        labels = {
            "speed": "推进器强化 +1",
            "projectile": "弹道扩展 +1",
            "damage": "火力强化 +12%",
            "shield": "应急护盾 +3秒",
            "repair": "机体修复",
        }
        if kind == "speed":
            self.player.speed_level = min(5, self.player.speed_level + 1)
        elif kind == "projectile":
            self.player.projectile_level = min(4, self.player.projectile_level + 1)
        elif kind == "damage":
            self.player.damage_level = min(10, self.player.damage_level + 1)
        elif kind == "shield":
            self.player.shield_remaining = min(8.0, self.player.shield_remaining + 3.0)
            self.shield_drop_cooldown = 18.0
        elif kind == "repair":
            self.player.health = min(self.player.spec.max_health, self.player.health + 25)
        self.show_toast(labels[kind])
        self.sounds.play("pickup", 0.8)
        self._radial_particles(self.player.pos, (90, 245, 255), 20, 120)

    def _update_effects(self, dt: float) -> None:
        self.impact_rings = [
            (p, c, life - dt, total, rad) for p, c, life, total, rad in self.impact_rings if life > dt
        ]
        self.particles = [particle for particle in self.particles if particle.update(dt)]
        self.floating_texts = [text for text in self.floating_texts if text.update(dt)]
        if self.player and self.state == "playing":
            if self.fx_rng.random() < 0.8:
                color = self.player.spec.primary
                self.particles.append(
                    Particle(
                        self.player.pos + pygame.Vector2(self.fx_rng.uniform(-8, 8), 29),
                        pygame.Vector2(self.fx_rng.uniform(-12, 12), self.fx_rng.uniform(90, 150)),
                        color,
                        self.fx_rng.uniform(2, 4),
                        0.28,
                        0.28,
                    )
                )

    def _hit_particles(
        self,
        pos: pygame.Vector2,
        color: tuple[int, int, int],
        count: int,
    ) -> None:
        for _ in range(count):
            direction = pygame.Vector2(1, 0).rotate(self.fx_rng.uniform(0, 360))
            self.particles.append(
                Particle(pos.copy(), direction * self.fx_rng.uniform(40, 130), color, 3, 0.2, 0.2)
            )

    def _radial_particles(
        self,
        pos: pygame.Vector2,
        color: tuple[int, int, int],
        count: int,
        speed: float,
    ) -> None:
        for index in range(count):
            direction = pygame.Vector2(0, -1).rotate(index * 360 / count + self.fx_rng.uniform(-4, 4))
            self.particles.append(
                Particle(
                    pos.copy(),
                    direction * self.fx_rng.uniform(speed * 0.55, speed),
                    color,
                    self.fx_rng.uniform(3, 7),
                    0.5,
                    0.5,
                )
            )

    def _explosion(
        self,
        pos: pygame.Vector2,
        color: tuple[int, int, int],
        count: int,
    ) -> None:
        self._radial_particles(pos, color, count, 230 if count > 20 else 150)

    def show_toast(self, text: str) -> None:
        self.toast = Toast(text, 2.2)

    def show_warning(self, kind: str, duration: float) -> None:
        self.warning = WarningState(kind, duration, duration)

    def add_shake(self, strength: float, duration: float) -> None:
        self.shake_strength = max(self.shake_strength, strength)
        self.shake_remaining = max(self.shake_remaining, duration)

    def finish_run(self, victory: bool) -> None:
        if self.state != "playing":
            return
        self.state = "result"
        self.result_victory = victory
        self.new_record = not self.practice and self.score > self.high_score
        if self.new_record:
            self.high_score = self.score
            self._save_high_score()
        if not (victory and self.boss and not self.boss.alive):
            self.sounds.play("victory" if victory else "defeat", 0.9)

    def _button_sound(self) -> None:
        self.sounds.play("button", 0.75)

    def draw(self) -> None:
        if self.state == "menu":
            self.hangar.draw(self, self.canvas)
        elif self.state == "selection":
            self.hangar.selection(self, self.canvas)
        elif self.state == "result":
            arcade.debrief(self, self.canvas)
        else:
            self.hangar.sky(self, self.canvas)
            self._draw_gameplay(self.canvas)
            if self.state == "upgrade":
                arcade.draw_upgrade(self, self.canvas)
            elif self.state == "paused":
                arcade.pause(self, self.canvas)

        window_size = self.screen.get_size()
        scale = min(window_size[0] / WIDTH, window_size[1] / HEIGHT)
        draw_size = (max(1, int(WIDTH * scale)), max(1, int(HEIGHT * scale)))
        self._viewport = pygame.Rect(
            (window_size[0] - draw_size[0]) // 2,
            (window_size[1] - draw_size[1]) // 2,
            draw_size[0],
            draw_size[1],
        )
        self.screen.fill((0, 0, 0))
        scaled = (
            self.canvas
            if draw_size == (WIDTH, HEIGHT)
            else pygame.transform.smoothscale(self.canvas, draw_size)
        )
        self.screen.blit(scaled, self._viewport)
        pygame.display.flip()

    def _draw_gameplay(self, surface: pygame.Surface) -> None:
        if self.player is None:
            return
        shake = pygame.Vector2()
        if self.state in ("playing", "breakup") and self.shake_remaining > 0:
            fade = min(1.0, self.shake_remaining / 0.2)
            # A capture and a live frame at the same simulation time must agree.
            camera = random.Random(self.camera_seed + round(self.seconds * 1000))
            shake.update(
                camera.uniform(-self.shake_strength, self.shake_strength) * fade,
                camera.uniform(-self.shake_strength, self.shake_strength) * fade,
            )

        world = self.world
        world.fill((0, 0, 0, 0))
        for x, y, _, _, layer in self.stars:
            if layer > 0:
                pygame.draw.aaline(world, (213, 236, 255, int(18 * layer)), (x, y), (x - 1, y + 6 * layer))
        if self.boss and self.boss.alive:
            arcade.draw_rails(world, self.boss)
        if self.state == "breakup" and self.breakup_age < 0.48:
            arcade.draw_carrier(self, world, self.boss)
        for p, color, life, total, radius in self.impact_rings:
            ring(world, p, color, life, total, radius)
        for particle in self.particles:
            particle.draw(world)
        for pickup in self.pickups:
            self._draw_pickup(world, pickup)
        for bullet in self.player_bullets:
            bullet.draw(world)
        for enemy in self.enemies:
            self._draw_enemy(world, enemy)
        if self.boss and self.boss.alive:
            arcade.draw_carrier(self, world, self.boss)
        for wingman in self.wingmen:
            self._draw_wingman(world, wingman)
        self._draw_player(world, self.player)
        for text in self.floating_texts:
            alpha = int(255 * min(1.0, text.ttl / 0.25))
            self.draw_text(world, text.text, 15, (*text.color, alpha), text.pos, bold=True)
        for bullet in self.enemy_bullets:
            if bullet.alive:
                bullet.draw(world)
        if self.player.focus:
            center = self.player.pos
            pygame.draw.circle(world, (7, 11, 23), center, self.player.core_radius + 3)
            pygame.draw.circle(world, WHITE, center, self.player.core_radius)
            pygame.draw.circle(world, (22, 171, 228), center, 4)
            pygame.draw.circle(world, (117, 221, 255, 144), center, 34, 1)
        surface.blit(world, (int(shake.x), int(shake.y)))

        if self.state == "breakup":
            arcade.draw_breakup(surface, self.boss, self.breakup_age)
            return
        arcade.draw_status(self, surface)
        # Fade only the controls near the ship. Keep the rail countdown readable.
        if (self.player.pos.x > 990 and self.player.pos.y > 515) or any(
            b.alive and b.pos.x > 1030 and b.pos.y > 577 for b in self.enemy_bullets
        ):
            hud = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            arcade.draw_skills(self, hud)
            hud.set_alpha(105)
            surface.blit(hud, (0, 0))
        else:
            arcade.draw_skills(self, surface)
        if self.warning.remaining > 0:
            self._draw_warning(surface)
        if self.toast.remaining > 0 and self.state == "playing":
            self._draw_toast(surface)

    def _draw_enemy(self, surface: pygame.Surface, enemy: Enemy) -> None:
        size = (106, 106) if enemy.spec.elite else (70, 70)
        sprite = self.assets.sprite(enemy.spec.sprite, size)
        rect = sprite.get_rect(center=(int(enemy.pos.x), int(enemy.pos.y)))
        surface.blit(sprite, rect)
        if enemy.flash > 0:
            arcade.glow(surface, enemy.pos, 36, (195, 156, 112))
        if 0 < enemy.shot_timer < 0.38 and enemy.pos.y < HEIGHT - 100:
            pygame.draw.circle(surface, (255, 193, 98), enemy.pos + (0, 24), 4 + int(enemy.shot_timer * 36), 2)

        if enemy.spec.elite:
            health_rect = pygame.Rect(int(enemy.pos.x - 42), int(enemy.pos.y + 47), 84, 6)
            pygame.draw.rect(surface, (35, 18, 45), health_rect, border_radius=3)
            fill = health_rect.copy()
            fill.width = int(fill.width * max(0.0, enemy.health / enemy.max_health))
            pygame.draw.rect(surface, (204, 65, 238), fill, border_radius=3)

    def _draw_wingman(self, surface: pygame.Surface, wingman: Wingman) -> None:
        sprite = self.assets.sprite("AE.png", (54, 54))
        surface.blit(sprite, sprite.get_rect(center=wingman.pos))
        pygame.draw.circle(surface, (80, 220, 255), wingman.pos, 28, 1)

    def _draw_player(self, surface: pygame.Surface, player: PlayerState) -> None:
        if player.spec.skill_type == "laser" and player.main_active > 0:
            active_elapsed = player.spec.skill_duration - player.main_active
            charge = min(1.0, active_elapsed / 0.4)
            height = int(player.pos.y)
            beam = self.laser
            if charge < 1:
                beam = pygame.transform.smoothscale(beam, (int(64 + charge * 97), HEIGHT))
            surface.blit(beam, (int(player.pos.x) - beam.get_width() // 2, 0), (0, 0, beam.get_width(), height))
            for i in range(12):
                y = int((i * 67 - active_elapsed * 550) % HEIGHT)
                if y + 24 < height:
                    x = int(player.pos.x + (-1 if i % 2 else 1) * (18 + i * 7 % 23) * charge)
                    pygame.draw.line(surface, (149, 249, 255, 185), (x, y), (x, y + 18), 2)
            if charge < 1:
                pygame.draw.circle(
                    surface,
                    (80, 235, 255),
                    (int(player.pos.x), int(player.pos.y - 30)),
                    int(36 - charge * 20),
                    2,
                )

        engine = pygame.Surface((64, 82), pygame.SRCALPHA)
        plume = 36 + int(math.sin(self.seconds * 25) * 7)
        for rr, opacity in ((24, 20), (16, 43), (9, 85)):
            pygame.draw.ellipse(engine, (*player.spec.primary, opacity), (32 - rr, 8, rr * 2, plume))
        pygame.draw.polygon(engine, (194, 245, 255, 210), ((27, 8), (37, 8), (32, plume + 16)))
        motors = {"aegis": (0,), "comet": (-10, 10), "bastion": (-16, 16)}
        for nozzle in motors[player.spec.ident]:
            surface.blit(engine, (int(player.pos.x) + nozzle - 32, int(player.pos.y) + 30))
        size = (98, 98) if player.spec.ident != "bastion" else (108, 108)
        sprite = self.assets.sprite(player.spec.sprite, size)
        if player.focus or player.surge:
            for offset in motors[player.spec.ident]:
                arcade.glow(surface, player.pos + (offset, 48), 17, (82, 154, 255))
        if player.flash_remaining > 0 and int(player.flash_remaining * 12) % 2 == 0:
            sprite = sprite.copy()
            sprite.set_alpha(100)
        surface.blit(sprite, sprite.get_rect(center=player.pos))

        tactical = TACTICAL_SKILLS[self.selected_tactical]
        shield = player.shield_remaining > 0 or (
            tactical.skill_type == "invulnerable" and player.tactical_active > 0
        )
        if shield:
            pulse = 3 + int((math.sin(self.seconds * 8) + 1) * 2)
            color = (
                tactical.color
                if tactical.skill_type == "invulnerable" and player.tactical_active > 0
                else (145, 95, 255)
            )
            pygame.draw.circle(surface, color, player.pos, 51 + pulse, 3)
            pygame.draw.circle(surface, (*color, 45), player.pos, 46, 1)

    def _draw_pickup(self, surface, pickup):
        arcade.pickup_icon(surface, pickup)

    def _draw_warning(self, surface):
        boss = self.warning.kind == "boss"
        area = pygame.Rect(384, 267, 512, 114)
        arcade.wash(surface, area, arcade.NAVY, 224)
        arcade.icon(surface, "triangle-alert", (443, 323), 41, arcade.CORAL)
        arcade.label(
            self, surface, "黑曜核心接近" if boss else "大规模编队接近", (496, 304), 26, arcade.WHITE, True
        )
        arcade.label(
            self,
            surface,
            "击破两侧炮组可切断射线" if boss else "保持移动，躲开瞄准弹",
            (496, 345),
            17,
            arcade.MUTED,
        )
        pygame.draw.rect(
            surface, arcade.ORANGE, (384, 379, int(512 * self.warning.remaining / self.warning.duration), 2)
        )

    def _draw_toast(self, surface):
        alpha = int(255 * min(1.0, self.toast.remaining * 2))
        area = pygame.Rect(453, 91, 374, 36)
        arcade.wash(surface, area, arcade.NAVY, int(alpha * 0.78))
        self.draw_text(surface, self.toast.text, 16, (*arcade.WHITE, alpha), area.center, bold=True)

    def draw_text(
        self,
        surface: pygame.Surface,
        text: str,
        size: int,
        color: tuple[int, ...],
        position: tuple[float, float] | pygame.Vector2,
        *,
        anchor: str = "center",
        bold: bool = False,
        shadow: bool = False,
    ) -> pygame.Rect:
        font = self.assets.font(size, bold)
        rendered = font.render(text, True, color[:3])
        if len(color) == 4:
            rendered.set_alpha(color[3])
        rect = rendered.get_rect()
        setattr(rect, anchor, (int(position[0]), int(position[1])))
        if shadow:
            shadow_image = font.render(text, True, (0, 0, 0))
            shadow_image.set_alpha(170)
            surface.blit(shadow_image, rect.move(2, 3))
        surface.blit(rendered, rect)
        return rect
