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
from .balance import (
    AIRCRAFT,
    BOSS_TIME,
    ELITE_TIMES,
    ENEMIES,
    TACTICAL_SKILLS,
    WAVES,
    AircraftSpec,
    TacticalSpec,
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

    @property
    def health_normalized(self) -> float:
        return max(0.0, self.health / self.spec.max_health)

    @property
    def damage_upgrade_multiplier(self) -> float:
        return 1.0 + self.damage_level * 0.12

    @property
    def move_multiplier(self) -> float:
        return 1.0 + self.speed_level * 0.09

    @property
    def projectile_count(self) -> int:
        return 1 + self.projectile_level

    @property
    def main_ready(self) -> bool:
        return self.main_cooldown <= 0

    @property
    def tactical_ready(self) -> bool:
        return self.tactical_cooldown <= 0

    def update_timers(self, dt: float) -> None:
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
        self.fire_timer = 0.16 / (1.4 if overdrive else 1.0)
        count = self.projectile_count
        spread = 0.0 if count <= 1 else 18.0
        damage = (
            11.0
            * self.spec.damage_multiplier
            * self.damage_upgrade_multiplier
            * (1.25 if overdrive else 1.0)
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
                    CYAN,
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
        pygame.display.set_caption("雷霆战机 · Python版")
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
        self.toast = Toast()
        self.warning = WarningState()
        self.shake_remaining = 0.0
        self.shake_strength = 0.0
        self.boss: Boss | None = None
        self.boss_sequence_started = False
        self.boss_spawn_delay = 0.0
        self.pressure_warning_shown = False
        self.next_spawn_time = 0.8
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
                    self.show_toast("游戏窗口已失去键盘焦点，请点击窗口继续")
            elif event.type == getattr(pygame, "WINDOWFOCUSGAINED", -1):
                if not self.window_focused and self.state == "playing":
                    self.show_toast("键盘焦点已恢复")
                self.window_focused = True

    @staticmethod
    def _is_tactical_key_event(event: pygame.event.Event) -> bool:
        key = getattr(event, "key", None)
        unicode_value = str(getattr(event, "unicode", "") or "").casefold()
        scancode = getattr(event, "scancode", None)
        return (
            key == pygame.K_q
            or unicode_value == "q"
            or scancode == getattr(pygame, "KSCAN_Q", 20)
        )

    def _handle_key_down(self, event: pygame.event.Event) -> None:
        key = getattr(event, "key", None)
        tactical_requested = self._is_tactical_key_event(event)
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
            elif key == pygame.K_LEFT:
                self.selected_aircraft = (self.selected_aircraft - 1) % len(AIRCRAFT)
            elif key == pygame.K_RIGHT:
                self.selected_aircraft = (self.selected_aircraft + 1) % len(AIRCRAFT)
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
            if key == pygame.K_ESCAPE:
                self.state = "playing"
        elif self.state == "result":
            if key in (pygame.K_RETURN, pygame.K_SPACE):
                self.start_run()
            elif key == pygame.K_ESCAPE:
                self.state = "menu"

    def _poll_skill_keys(self) -> None:
        if self.state != "playing":
            self.q_poll_latched = False
            self.space_poll_latched = False
            return
        pressed = pygame.key.get_pressed()
        q_down = bool(pressed[pygame.K_q]) or (
            self.window_focused and self._windows_virtual_key_down(0x51)
        )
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
            if pygame.Rect(455, 350, 370, 78).collidepoint(pos):
                self._button_sound()
                self.state = "selection"
            elif pygame.Rect(530, 450, 220, 58).collidepoint(pos):
                self.running = False
        elif self.state == "selection" and button == 1:
            for index in range(3):
                if pygame.Rect(145 + index * 365, 98, 270, 72).collidepoint(pos):
                    self.selected_aircraft = index
                    self._button_sound()
                    return
                if pygame.Rect(165 + index * 355, 435, 270, 48).collidepoint(pos):
                    self.selected_tactical = index
                    self._button_sound()
                    return
                if pygame.Rect(493 + index * 102, 568, 90, 36).collidepoint(pos):
                    self.selected_intensity = index
                    self._button_sound()
                    return
            if pygame.Rect(694, 638, 230, 54).collidepoint(pos):
                self._button_sound()
                self.start_run()
            elif pygame.Rect(365, 638, 200, 54).collidepoint(pos):
                self._button_sound()
                self.state = "menu"
        elif self.state == "playing":
            if button == 1:
                if pygame.Rect(1206, 127, 54, 54).collidepoint(pos):
                    if self.player:
                        self.player.dragging = False
                    self._button_sound()
                    self.state = "paused"
                elif self.player and self.player.pos.distance_to(pos) <= self.drag_capture_radius:
                    self.player.dragging = True
                    self.player.drag_offset = self.player.pos - pos
                elif pygame.Rect(1044, 570, 102, 132).collidepoint(pos):
                    self.request_tactical_skill()
                elif pygame.Rect(1147, 565, 106, 137).collidepoint(pos):
                    self.request_main_skill()
            elif button == 2:
                self.request_tactical_skill()
            elif button == 3:
                self.request_main_skill()
        elif self.state == "paused" and button == 1:
            if pygame.Rect(480, 330, 320, 64).collidepoint(pos):
                self._button_sound()
                self.state = "playing"
            elif pygame.Rect(480, 414, 320, 64).collidepoint(pos):
                self._button_sound()
                self.start_run()
            elif pygame.Rect(480, 498, 320, 64).collidepoint(pos):
                self._button_sound()
                self.state = "menu"
            elif pygame.Rect(480, 604, 320, 24).collidepoint(pos):
                self.sounds.set_volume((pos.x - 480) / 320)
        elif self.state == "result" and button == 1:
            if pygame.Rect(480, 440, 320, 66).collidepoint(pos):
                self._button_sound()
                self.start_run()
            elif pygame.Rect(480, 525, 320, 62).collidepoint(pos):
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

    def start_run(self) -> None:
        self.state = "playing"
        self.player = PlayerState(AIRCRAFT[self.selected_aircraft])
        self.score = 0
        self.elapsed = 0.0
        self.result_victory = False
        self.warning = WarningState()
        self.toast = Toast()
        self.boss = None
        self.boss_sequence_started = False
        self.boss_spawn_delay = 0.0
        self.pressure_warning_shown = False
        self.next_spawn_time = 0.8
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
        self.kills_since_drop = 0
        self.seconds_since_drop = 0.0
        self.last_drop = ""
        self.shield_drop_cooldown = 0.0
        self.q_poll_latched = False
        self.space_poll_latched = False

    def update(self, dt: float) -> None:
        self._update_stars(dt)
        if self.state != "playing" or self.player is None:
            return

        self._poll_skill_keys()
        self.elapsed += dt
        self.player.update_timers(dt)
        self.toast.remaining = max(0.0, self.toast.remaining - dt)
        self.warning.remaining = max(0.0, self.warning.remaining - dt)
        self.shake_remaining = max(0.0, self.shake_remaining - dt)
        self.seconds_since_drop += dt
        self.shield_drop_cooldown = max(0.0, self.shield_drop_cooldown - dt)

        if not self.pressure_warning_shown and 97.0 <= self.elapsed < BOSS_TIME:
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
        self._update_spawning(dt)
        self._update_entities(dt)
        self._handle_collisions()
        self._update_effects(dt)

        if self.player.health <= 0 and self.state == "playing":
            self.finish_run(False)

    def _update_stars(self, dt: float) -> None:
        speed_multiplier = 1.0 if self.state == "playing" else 0.45
        for star in self.stars:
            star[1] += star[2] * dt * speed_multiplier
            if star[1] > HEIGHT + 10:
                star[0] = self.rng.uniform(0, WIDTH)
                star[1] = -10

    def _update_player_movement(self, dt: float) -> None:
        assert self.player is not None
        if self.player.dragging:
            if not pygame.mouse.get_pressed(3)[0]:
                self.player.dragging = False
            else:
                target = self.logical_mouse() + self.player.drag_offset
                self.player.pos.update(target)
        else:
            keys = pygame.key.get_pressed()
            direction = pygame.Vector2(
                int(keys[pygame.K_d] or keys[pygame.K_RIGHT])
                - int(keys[pygame.K_a] or keys[pygame.K_LEFT]),
                int(keys[pygame.K_s] or keys[pygame.K_DOWN])
                - int(keys[pygame.K_w] or keys[pygame.K_UP]),
            )
            if direction.length_squared() > 1:
                direction = direction.normalize()
            self.player.pos += (
                direction
                * self.player.spec.move_speed
                * self.player.move_multiplier
                * dt
            )
        radius = self.player.spec.hit_radius
        self.player.pos.x = max(radius, min(WIDTH - radius, self.player.pos.x))
        self.player.pos.y = max(65, min(HEIGHT - radius, self.player.pos.y))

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
        if (
            self.boss
            and self.boss.alive
            and not self.boss.entering
            and abs(self.boss.pos.x - self.player.pos.x) <= beam_half_width + 72
        ):
            cap = laser_boss_damage_cap(self.boss.MAX_HEALTH)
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
                bullet
                for bullet in self.enemy_bullets
                if bullet.pos.distance_to(player.pos) > 230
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
                    self.boss = Boss()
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
        if (
            active_elites < snapshot.max_elite_enemies
            and self.rng.random() < snapshot.elite_chance
        ):
            self._spawn_enemy("elite", self.rng.uniform(80, WIDTH - 80), -65)
        elif active_normal < snapshot.max_normal_enemies and self.spawned_in_wave < wave.count:
            remaining_budget = snapshot.max_normal_enemies - active_normal
            remaining_wave = wave.count - self.spawned_in_wave
            group_size = max(1, min(wave.group_size, remaining_budget, remaining_wave))
            self.spawned_in_wave += self._spawn_formation(wave, group_size)

        cadence = min(wave.spacing, snapshot.spawn_interval)
        self.next_spawn_time = self.elapsed + cadence * self.rng.uniform(0.9, 1.08)

    def _spawn_formation(self, wave: WaveSpec, group_size: int) -> int:
        center_x = self.rng.uniform(170, WIDTH - 170)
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
        self.enemies.append(
            Enemy(ENEMIES[enemy_id], difficulty_at(self.elapsed), (x, y), self.rng)
        )

    def _update_entities(self, dt: float) -> None:
        assert self.player is not None
        for bullet in self.player_bullets:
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
            if boss_bullets:
                self.enemy_bullets.extend(boss_bullets)
                self.sounds.play("enemy_shot", 0.28)
            if summon:
                self._spawn_enemy("scout", max(70, self.boss.pos.x - 90), 85)
                self._spawn_enemy("weaver", min(WIDTH - 70, self.boss.pos.x + 90), 85)
            if phase:
                self.show_toast(f"首领进入第 {phase} 阶段")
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
                    self.floating_texts.append(
                        FloatingText(enemy.pos.copy(), f"{bullet.damage:.0f}", (166, 242, 255))
                    )
                    if killed:
                        self._enemy_killed(enemy)
                    else:
                        self._hit_particles(bullet.pos, CYAN, 4)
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
                self.floating_texts.append(
                    FloatingText(
                        self.boss.pos + pygame.Vector2(0, 45),
                        f"{bullet.damage:.0f}",
                        (255, 192, 90),
                    )
                )
                if self.boss.take_damage(bullet.damage):
                    self._boss_defeated()

        for bullet in self.enemy_bullets:
            if bullet.alive and circles_overlap(
                bullet.pos,
                bullet.radius,
                self.player.pos,
                self.player.spec.hit_radius,
            ):
                bullet.alive = False
                self.damage_player(bullet.damage)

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

    def damage_player(self, damage: float) -> None:
        assert self.player is not None
        immune = (
            self.player.hit_invulnerability > 0
            or self.player.shield_remaining > 0
            or (
                TACTICAL_SKILLS[self.selected_tactical].skill_type == "invulnerable"
                and self.player.tactical_active > 0
            )
        )
        if immune:
            return
        self.player.health = max(0.0, self.player.health - max(0.0, damage))
        self.player.hit_invulnerability = 0.8
        self.player.flash_remaining = 0.8
        self.sounds.play("hit", 0.8)
        self.add_shake(9, 0.17)

    def _enemy_killed(self, enemy: Enemy) -> None:
        self.score += enemy.spec.score
        self._explosion(enemy.pos, enemy.spec.color, 22 if enemy.spec.elite else 12)
        self.sounds.play("explosion", 0.28 if enemy.spec.elite else 0.13)
        self._try_drop(enemy.pos, enemy.spec.elite)

    def _boss_defeated(self) -> None:
        if not self.boss:
            return
        self.score += 10_000
        self._explosion(self.boss.pos, (255, 80, 36), 80)
        self.add_shake(18, 0.8)
        self.finish_run(True)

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
        self.particles = [particle for particle in self.particles if particle.update(dt)]
        self.floating_texts = [text for text in self.floating_texts if text.update(dt)]
        if self.player and self.state == "playing":
            if self.rng.random() < 0.8:
                color = self.player.spec.primary
                self.particles.append(
                    Particle(
                        self.player.pos + pygame.Vector2(self.rng.uniform(-8, 8), 29),
                        pygame.Vector2(self.rng.uniform(-12, 12), self.rng.uniform(90, 150)),
                        color,
                        self.rng.uniform(2, 4),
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
            direction = pygame.Vector2(1, 0).rotate(self.rng.uniform(0, 360))
            self.particles.append(
                Particle(pos.copy(), direction * self.rng.uniform(40, 130), color, 3, 0.2, 0.2)
            )

    def _radial_particles(
        self,
        pos: pygame.Vector2,
        color: tuple[int, int, int],
        count: int,
        speed: float,
    ) -> None:
        for index in range(count):
            direction = pygame.Vector2(0, -1).rotate(index * 360 / count + self.rng.uniform(-4, 4))
            self.particles.append(
                Particle(
                    pos.copy(),
                    direction * self.rng.uniform(speed * 0.55, speed),
                    color,
                    self.rng.uniform(3, 7),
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
        if self.score > self.high_score:
            self.high_score = self.score
            self._save_high_score()
        self.sounds.play("victory" if victory else "defeat", 0.9)

    def _button_sound(self) -> None:
        self.sounds.play("button", 0.75)

    def draw(self) -> None:
        self.canvas.fill((1, 5, 18))
        self._draw_starfield(self.canvas)
        if self.state == "menu":
            self._draw_menu(self.canvas)
        elif self.state == "selection":
            self._draw_selection(self.canvas)
        else:
            self._draw_gameplay(self.canvas)
            if self.state == "paused":
                self._draw_pause(self.canvas)
            elif self.state == "result":
                self._draw_result(self.canvas)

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
        scaled = pygame.transform.smoothscale(self.canvas, draw_size)
        self.screen.blit(scaled, self._viewport)
        pygame.display.flip()

    def _draw_starfield(self, surface: pygame.Surface) -> None:
        for x, y, _, size, layer in self.stars:
            color = (
                (60, 105, 130)
                if layer == 0
                else (90, 175, 205)
                if layer == 1
                else (170, 226, 244)
            )
            length = int(3 + layer * 3)
            pygame.draw.ellipse(
                surface,
                color,
                pygame.Rect(int(x - size), int(y - length / 2), int(size * 2 + 1), length),
            )

    def _draw_menu(self, surface: pygame.Surface) -> None:
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((2, 8, 25, 155))
        surface.blit(overlay, (0, 0))
        self.draw_text(surface, "独立空战网络", 23, CYAN, (WIDTH / 2, 176), bold=True)
        self.draw_text(surface, "雷霆战机", 84, WHITE, (WIDTH / 2, 264), bold=True, shadow=True)
        self.draw_text(
            surface,
            "驾驶三种战机，突破敌方编队并摧毁黑曜核心",
            24,
            (174, 200, 230),
            (WIDTH / 2, 328),
        )
        self.draw_button(surface, pygame.Rect(455, 350, 370, 78), "选择战机", True)
        self.draw_button(surface, pygame.Rect(530, 450, 220, 58), "退出游戏", False)
        self.draw_text(
            surface,
            "移动：WASD / 方向键 / 拖拽战机　·　主技能：空格 / 右键 / 点击　·　子技能：q/Q / 中键 / 点击",
            18,
            (111, 147, 181),
            (WIDTH / 2, 580),
        )
        self.draw_text(surface, "Python / Pygame 独立复刻版", 16, (72, 105, 139), (WIDTH / 2, 640))

    def _draw_selection(self, surface: pygame.Surface) -> None:
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((2, 8, 25, 120))
        surface.blit(overlay, (0, 0))
        self.draw_text(surface, "选择你的战机", 42, WHITE, (WIDTH / 2, 48), bold=True, shadow=True)

        mouse = self.logical_mouse()
        for index, aircraft in enumerate(AIRCRAFT):
            rect = pygame.Rect(145 + index * 365, 98, 270, 72)
            selected = index == self.selected_aircraft
            self.draw_button(
                surface,
                rect,
                f"{aircraft.name}\n耐久 {aircraft.max_health:.0f}　·　速度 {aircraft.move_speed / 50:.1f}",
                selected,
                font_size=18,
                hovered=rect.collidepoint(mouse),
            )

        aircraft = AIRCRAFT[self.selected_aircraft]
        card_rect = pygame.Rect(294, 187, 692, 224)
        self.draw_panel(surface, card_rect, (8, 18, 39, 240), (25, 74, 112))
        preview = self.assets.sprite(aircraft.sprite, (165, 165))
        surface.blit(preview, preview.get_rect(center=(430, 300)))
        self.draw_text(surface, aircraft.name, 34, aircraft.primary, (720, 224), bold=True)
        self.draw_text(surface, aircraft.description, 18, (191, 210, 232), (720, 258))
        lines = (
            f"耐久　{aircraft.max_health:.0f}",
            f"速度　{aircraft.move_speed / 50:.1f}",
            f"伤害　×{aircraft.damage_multiplier:.2f}",
            f"技能　{aircraft.skill_name}",
            aircraft.skill_description,
        )
        for line_index, line in enumerate(lines):
            self.draw_text(
                surface,
                line,
                17 if line_index < 4 else 16,
                WHITE if line_index < 4 else (170, 201, 225),
                (720, 291 + line_index * 24),
            )

        self.draw_text(surface, "选择战术子技能", 22, (174, 228, 255), (WIDTH / 2, 423), bold=True)
        for index, tactical in enumerate(TACTICAL_SKILLS):
            rect = pygame.Rect(165 + index * 355, 435, 270, 48)
            self.draw_button(
                surface,
                rect,
                tactical.name,
                index == self.selected_tactical,
                font_size=18,
                hovered=rect.collidepoint(mouse),
            )

        tactical = TACTICAL_SKILLS[self.selected_tactical]
        tier = tactical.tiers[self.selected_intensity]
        effect = (
            f"2 架友军 / {tier.strength:g} 秒"
            if tactical.skill_type == "support"
            else f"无敌 {tier.strength:g} 秒"
            if tactical.skill_type == "invulnerable"
            else f"回复 {tier.strength * 100:.0f}% 最大耐久"
        )
        self.draw_text(
            surface,
            f"战术子技能　{tactical.name}（{tier.name}）",
            17,
            tactical.color,
            (WIDTH / 2, 508),
            bold=True,
        )
        self.draw_text(surface, tactical.description, 15, (173, 211, 232), (WIDTH / 2, 533))
        self.draw_text(surface, f"效果　{effect}　·　冷却 {tier.cooldown:.0f} 秒", 15, tactical.color, (WIDTH / 2, 554))

        for index, name in enumerate(("轻量", "标准", "强化")):
            rect = pygame.Rect(493 + index * 102, 568, 90, 36)
            self.draw_button(
                surface,
                rect,
                name,
                index == self.selected_intensity,
                font_size=16,
                hovered=rect.collidepoint(mouse),
            )
        self.draw_button(surface, pygame.Rect(365, 638, 200, 54), "返回", False)
        self.draw_button(surface, pygame.Rect(694, 638, 230, 54), "确认出战", True)

    def _draw_gameplay(self, surface: pygame.Surface) -> None:
        if self.player is None:
            return
        shake = pygame.Vector2()
        if self.shake_remaining > 0:
            fade = min(1.0, self.shake_remaining / 0.2)
            shake.update(
                self.rng.uniform(-self.shake_strength, self.shake_strength) * fade,
                self.rng.uniform(-self.shake_strength, self.shake_strength) * fade,
            )

        world = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        for particle in self.particles:
            particle.draw(world)
        for pickup in self.pickups:
            self._draw_pickup(world, pickup)
        for bullet in self.player_bullets:
            bullet.draw(world)
        for bullet in self.enemy_bullets:
            bullet.draw(world)
        for enemy in self.enemies:
            self._draw_enemy(world, enemy)
        if self.boss and self.boss.alive:
            self._draw_boss(world, self.boss)
        for wingman in self.wingmen:
            self._draw_wingman(world, wingman)
        self._draw_player(world, self.player)
        for text in self.floating_texts:
            alpha = int(255 * min(1.0, text.ttl / 0.25))
            self.draw_text(world, text.text, 15, (*text.color, alpha), text.pos, bold=True)
        surface.blit(world, (int(shake.x), int(shake.y)))

        self._draw_hud(surface)
        if self.warning.remaining > 0:
            self._draw_warning(surface)
        if self.toast.remaining > 0:
            self._draw_toast(surface)

    def _draw_enemy(self, surface: pygame.Surface, enemy: Enemy) -> None:
        size = (106, 106) if enemy.spec.elite else (70, 70)
        sprite = self.assets.sprite(enemy.spec.sprite, size)
        rect = sprite.get_rect(center=(int(enemy.pos.x), int(enemy.pos.y)))
        surface.blit(sprite, rect)
        if enemy.flash > 0:
            pygame.draw.circle(surface, (255, 255, 255), enemy.pos, enemy.radius, 2)
        if enemy.spec.elite:
            health_rect = pygame.Rect(int(enemy.pos.x - 42), int(enemy.pos.y + 47), 84, 6)
            pygame.draw.rect(surface, (35, 18, 45), health_rect, border_radius=3)
            fill = health_rect.copy()
            fill.width = int(fill.width * max(0.0, enemy.health / enemy.max_health))
            pygame.draw.rect(surface, (204, 65, 238), fill, border_radius=3)

    def _draw_boss(self, surface: pygame.Surface, boss: Boss) -> None:
        sprite = self.assets.sprite("Boss_ObsidianCore.png", (220, 220))
        surface.blit(sprite, sprite.get_rect(center=boss.pos))
        if boss.flash > 0:
            pygame.draw.circle(surface, (255, 245, 230), boss.pos, boss.radius + 5, 3)

    def _draw_wingman(self, surface: pygame.Surface, wingman: Wingman) -> None:
        sprite = self.assets.sprite("Player_Aegis.png", (54, 54))
        surface.blit(sprite, sprite.get_rect(center=wingman.pos))
        pygame.draw.circle(surface, (80, 220, 255), wingman.pos, 28, 1)

    def _draw_player(self, surface: pygame.Surface, player: PlayerState) -> None:
        if player.spec.skill_type == "laser" and player.main_active > 0:
            active_elapsed = player.spec.skill_duration - player.main_active
            charge = min(1.0, active_elapsed / 0.4)
            width = int(26 + charge * 42)
            beam = pygame.Surface((width * 3, int(player.pos.y)), pygame.SRCALPHA)
            center = beam.get_width() // 2
            pygame.draw.rect(
                beam,
                (20, 210, 255, int(80 + charge * 100)),
                pygame.Rect(center - width // 2, 0, width, beam.get_height()),
            )
            pygame.draw.rect(
                beam,
                (225, 255, 255, int(100 + charge * 150)),
                pygame.Rect(center - max(2, width // 8), 0, max(4, width // 4), beam.get_height()),
            )
            surface.blit(beam, (int(player.pos.x - beam.get_width() / 2), 0))
            if charge < 1:
                pygame.draw.circle(
                    surface,
                    (80, 235, 255),
                    (int(player.pos.x), int(player.pos.y - 30)),
                    int(36 - charge * 20),
                    2,
                )

        size = (98, 98) if player.spec.ident != "bastion" else (108, 108)
        sprite = self.assets.sprite(player.spec.sprite, size)
        if player.flash_remaining > 0 and int(player.flash_remaining * 12) % 2 == 0:
            sprite = sprite.copy()
            sprite.set_alpha(100)
        surface.blit(sprite, sprite.get_rect(center=player.pos))

        tactical = TACTICAL_SKILLS[self.selected_tactical]
        shield = player.shield_remaining > 0 or (
            tactical.skill_type == "invulnerable" and player.tactical_active > 0
        )
        if shield:
            pulse = 3 + int((math.sin(pygame.time.get_ticks() * 0.008) + 1) * 2)
            color = tactical.color if tactical.skill_type == "invulnerable" and player.tactical_active > 0 else (145, 95, 255)
            pygame.draw.circle(surface, color, player.pos, 51 + pulse, 3)
            pygame.draw.circle(surface, (*color, 45), player.pos, 46, 1)

    def _draw_pickup(self, surface: pygame.Surface, pickup: Pickup) -> None:
        pos = (int(pickup.pos.x), int(pickup.pos.y))
        pygame.draw.circle(surface, (12, 25, 48), pos, 22)
        pygame.draw.circle(surface, pickup.color, pos, 21, 4)
        glyph = {
            "speed": "速",
            "projectile": "弹",
            "damage": "火",
            "shield": "盾",
            "repair": "+",
        }[pickup.kind]
        self.draw_text(surface, glyph, 18, WHITE, pos, bold=True)

    def _draw_hud(self, surface: pygame.Surface) -> None:
        assert self.player is not None
        self.draw_panel(surface, pygame.Rect(18, 18, 340, 102), (4, 12, 34, 220), (15, 58, 82))
        self.draw_text(surface, self.player.spec.name, 22, self.player.spec.primary, (180, 38), bold=True)
        health_rect = pygame.Rect(42, 68, 290, 20)
        pygame.draw.rect(surface, (20, 28, 42), health_rect)
        ratio = self.player.health_normalized
        health_color = GREEN if ratio > 0.65 else (226, 190, 45) if ratio > 0.3 else RED
        fill = health_rect.copy()
        fill.width = int(fill.width * ratio)
        pygame.draw.rect(surface, health_color, fill)
        if ratio <= 0.3:
            pulse = int(100 + (math.sin(pygame.time.get_ticks() * 0.012) + 1) * 70)
            pygame.draw.rect(surface, (255, 70, 45, pulse), health_rect, 2)
        self.draw_text(
            surface,
            f"耐久　{math.ceil(self.player.health)} / {math.ceil(self.player.spec.max_health)}",
            16,
            WHITE,
            (42, 103),
            anchor="midleft",
            bold=True,
        )

        self.draw_panel(surface, pygame.Rect(1005, 18, 257, 102), (4, 12, 34, 220), (15, 58, 82))
        self.draw_text(surface, f"最高　{max(self.high_score, self.score):,}", 15, (140, 171, 205), (1133, 42))
        self.draw_text(surface, f"得分　{self.score:,}", 26, WHITE, (1133, 79), bold=True)
        self.draw_button(surface, pygame.Rect(1206, 127, 54, 54), "Ⅱ", False, font_size=22)

        self.draw_text(
            surface,
            f"推进 {self.player.speed_level}　弹道 {self.player.projectile_level}　火力 {self.player.damage_level}",
            18,
            (190, 229, 255),
            (WIDTH / 2, 28),
            bold=True,
        )
        snapshot = difficulty_at(self.elapsed)
        remaining = max(0.0, BOSS_TIME - self.elapsed)
        shield = f"　护盾 {self.player.shield_remaining:.1f}秒" if self.player.shield_remaining > 0 else ""
        self.draw_text(
            surface,
            f"{snapshot.stage_name}　时间 {int(self.elapsed // 60):02d}:{int(self.elapsed % 60):02d}　"
            f"首领 {int(remaining // 60):02d}:{int(remaining % 60):02d}{shield}",
            16,
            (181, 203, 231),
            (WIDTH / 2, 64),
        )

        if self.boss and self.boss.alive:
            rect = pygame.Rect(320, 102, 640, 58)
            self.draw_panel(surface, rect, (38, 4, 13, 230), (110, 18, 25))
            self.draw_text(surface, "黑曜核心", 18, (255, 73, 56), (WIDTH / 2, 118), bold=True)
            bar = pygame.Rect(346, 138, 588, 10)
            pygame.draw.rect(surface, (50, 20, 28), bar)
            fill = bar.copy()
            fill.width = int(fill.width * self.boss.normalized_health)
            pygame.draw.rect(surface, (242, 31, 46), fill)

        tactical = TACTICAL_SKILLS[self.selected_tactical]
        tier = tactical.tiers[self.selected_intensity]
        repair_full = tactical.skill_type == "repair" and self.player.health >= self.player.spec.max_health - 0.01
        self._draw_skill_widget(
            surface,
            pygame.Vector2(1095, 625),
            88,
            tactical.skill_type,
            tactical.color,
            tactical.name,
            "Q",
            self.player.tactical_cooldown,
            tier.cooldown,
            self.player.tactical_active,
            repair_full,
        )
        self._draw_skill_widget(
            surface,
            pygame.Vector2(1200, 625),
            96,
            self.player.spec.skill_type,
            self.player.spec.primary,
            self.player.spec.skill_name,
            "空格",
            self.player.main_cooldown,
            self.player.spec.skill_cooldown,
            self.player.main_active,
            False,
        )

    def _draw_skill_widget(
        self,
        surface: pygame.Surface,
        center: pygame.Vector2,
        size: int,
        kind: str,
        color: tuple[int, int, int],
        label: str,
        key: str,
        cooldown_remaining: float,
        cooldown_duration: float,
        active_remaining: float,
        unavailable: bool,
    ) -> None:
        icon = self.assets.skill_icon(kind, color, size)
        rect = icon.get_rect(center=center)
        hover_rect = pygame.Rect(
            center.x - size * 0.58,
            center.y - size * 0.58,
            size * 1.16,
            size * 1.42,
        )
        hovered = hover_rect.collidepoint(self.logical_mouse())
        ready = cooldown_remaining <= 0 and not unavailable
        progress = 1.0 if cooldown_remaining <= 0 else 1.0 - cooldown_remaining / max(0.1, cooldown_duration)
        dim = icon.copy()
        dim.set_alpha(72 if not unavailable else 48)
        surface.blit(dim, rect)
        if not unavailable:
            clip_height = int(size * max(0.0, min(1.0, progress)))
            if active_remaining > 0 or ready:
                clip_height = size
            if clip_height > 0:
                area = pygame.Rect(0, size - clip_height, size, clip_height)
                surface.blit(icon, (rect.x, rect.y + size - clip_height), area)
            if 0 < cooldown_remaining and active_remaining <= 0:
                line_y = rect.bottom - clip_height
                pygame.draw.line(
                    surface,
                    (210, 252, 255),
                    (rect.x + int(size * 0.17), line_y),
                    (rect.right - int(size * 0.17), line_y),
                    3,
                )

        ticks = pygame.time.get_ticks() / 1000
        if ready:
            radius = size // 2 + 4 + int((math.sin(ticks * 5.2) + 1) * 1.5)
            pygame.draw.circle(surface, color, center, radius, 3)
        elif active_remaining > 0:
            radius = size // 2 + 5
            for segment in range(4):
                start = ticks * 2.0 + segment * math.pi / 2
                pygame.draw.arc(
                    surface,
                    color,
                    pygame.Rect(center.x - radius, center.y - radius, radius * 2, radius * 2),
                    start,
                    start + 0.72,
                    4,
                )
        else:
            pygame.draw.circle(surface, (*color, 90), center, size // 2 + 4, 2)
        if hovered:
            pygame.draw.circle(surface, (235, 252, 255), center, size // 2 + 8, 2)

        if active_remaining > 0:
            timer = f"{active_remaining:.1f}" if active_remaining < 10 else f"{math.ceil(active_remaining)}"
        elif unavailable:
            timer = "满"
        elif ready:
            timer = "就绪"
        else:
            timer = f"{cooldown_remaining:.1f}" if cooldown_remaining <= 10 else f"{math.ceil(cooldown_remaining)}"
        self.draw_text(surface, timer, 21 if len(timer) <= 2 else 17, WHITE if not unavailable else MUTED, center, bold=True)

        badge_center = pygame.Vector2(rect.right - 6, rect.y + 8)
        pygame.draw.circle(surface, (5, 18, 38), badge_center, 15)
        pygame.draw.circle(surface, color if not unavailable else MUTED, badge_center, 15, 2)
        self.draw_text(surface, key, 10 if key == "空格" else 12, WHITE, badge_center, bold=True)
        self.draw_text(
            surface,
            label,
            13,
            color if not unavailable else MUTED,
            (center.x, rect.bottom + 12),
            bold=True,
        )
        self.draw_text(
            surface,
            f"{key} / 点击",
            10,
            (124, 157, 185),
            (center.x, rect.bottom + 29),
        )

    def _draw_warning(self, surface: pygame.Surface) -> None:
        wave = 0.5 + 0.5 * math.sin(pygame.time.get_ticks() / 1000 * math.pi * 2.2)
        alpha = int(55 + wave * 180)
        frame = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        pygame.draw.rect(frame, (255, 18, 8, alpha), pygame.Rect(0, 0, WIDTH, HEIGHT), 13)
        progress = 1.0 - self.warning.remaining / max(0.1, self.warning.duration)
        scanner_x = int(progress * WIDTH)
        pygame.draw.ellipse(frame, (255, 70, 30, alpha), pygame.Rect(scanner_x - 70, 0, 140, 16))
        plate = pygame.Rect(390, 260, 500, 116)
        pygame.draw.rect(frame, (75, 3, 8, 190), plate)
        pygame.draw.rect(frame, (255, 45, 28, alpha), plate, 2)
        surface.blit(frame, (0, 0))
        if self.warning.kind == "boss":
            text = "警告：高能反应接近\n黑曜核心即将抵达"
        else:
            text = f"警告：大规模编队接近\n{max(1, math.ceil(self.warning.remaining))}"
        lines = text.splitlines()
        for index, line in enumerate(lines):
            self.draw_text(
                surface,
                line,
                31 if index == 0 else 27,
                (255, 94, 74),
                (WIDTH / 2, 296 + index * 38),
                bold=True,
                shadow=True,
            )

    def _draw_toast(self, surface: pygame.Surface) -> None:
        alpha = int(255 * min(1.0, self.toast.remaining * 2))
        plate = pygame.Surface((430, 48), pygame.SRCALPHA)
        plate.fill((5, 24, 48, int(alpha * 0.88)))
        surface.blit(plate, (425, 206))
        self.draw_text(surface, self.toast.text, 18, (224, 245, 255, alpha), (WIDTH / 2, 230), bold=True)

    def _draw_pause(self, surface: pygame.Surface) -> None:
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((1, 4, 14, 230))
        surface.blit(overlay, (0, 0))
        self.draw_text(surface, "游戏暂停", 54, WHITE, (WIDTH / 2, 220), bold=True, shadow=True)
        self.draw_button(surface, pygame.Rect(480, 330, 320, 64), "继续战斗", True)
        self.draw_button(surface, pygame.Rect(480, 414, 320, 64), "重新开始", False)
        self.draw_button(surface, pygame.Rect(480, 498, 320, 64), "返回主菜单", False)
        self.draw_text(surface, "主音量", 16, MUTED, (WIDTH / 2, 586))
        slider = pygame.Rect(480, 604, 320, 24)
        pygame.draw.rect(surface, (23, 35, 51), slider, border_radius=12)
        fill = slider.copy()
        fill.width = int(fill.width * self.sounds.volume)
        pygame.draw.rect(surface, CYAN, fill, border_radius=12)

    def _draw_result(self, surface: pygame.Surface) -> None:
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((1, 4, 14, 238))
        surface.blit(overlay, (0, 0))
        title = "任务完成" if self.result_victory else "战机损毁"
        color = (76, 255, 174) if self.result_victory else (255, 66, 52)
        self.draw_text(surface, title, 58, color, (WIDTH / 2, 230), bold=True, shadow=True)
        self.draw_text(surface, f"本局得分　{self.score:,}", 28, WHITE, (WIDTH / 2, 328), bold=True)
        self.draw_text(surface, f"最高得分　{self.high_score:,}", 21, MUTED, (WIDTH / 2, 370))
        self.draw_button(surface, pygame.Rect(480, 440, 320, 66), "再次出战", True)
        self.draw_button(surface, pygame.Rect(480, 525, 320, 62), "返回主菜单", False)

    def draw_panel(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        color: tuple[int, ...],
        border: tuple[int, int, int],
    ) -> None:
        panel = pygame.Surface(rect.size, pygame.SRCALPHA)
        pygame.draw.rect(panel, color, panel.get_rect(), border_radius=8)
        pygame.draw.rect(panel, (*border, 180), panel.get_rect(), 1, border_radius=8)
        surface.blit(panel, rect)

    def draw_button(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        label: str,
        primary: bool,
        *,
        font_size: int = 21,
        hovered: bool | None = None,
    ) -> None:
        if hovered is None:
            hovered = rect.collidepoint(self.logical_mouse())
        base = (18, 87, 137) if primary else (9, 22, 43)
        if hovered:
            base = (31, 136, 185) if primary else (17, 48, 76)
        pygame.draw.rect(surface, base, rect, border_radius=5)
        pygame.draw.rect(surface, (38, 151, 204) if primary else (30, 73, 104), rect, 1, border_radius=5)
        lines = label.splitlines()
        for index, line in enumerate(lines):
            self.draw_text(
                surface,
                line,
                font_size if len(lines) == 1 else max(14, font_size - 2),
                WHITE,
                (rect.centerx, rect.centery + (index - (len(lines) - 1) / 2) * (font_size + 2)),
                bold=True,
            )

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
