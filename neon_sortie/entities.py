from __future__ import annotations

import math
import random
from dataclasses import dataclass

import pygame

from .balance import DifficultySnapshot, EnemySpec


WIDTH = 1280
HEIGHT = 720


def circles_overlap(
    first: pygame.Vector2,
    first_radius: float,
    second: pygame.Vector2,
    second_radius: float,
) -> bool:
    total = first_radius + second_radius
    return first.distance_squared_to(second) <= total * total


@dataclass
class Bullet:
    pos: pygame.Vector2
    vel: pygame.Vector2
    damage: float
    friendly: bool
    radius: float
    color: tuple[int, int, int]
    alive: bool = True
    age: float = 0.0

    def update(self, dt: float) -> None:
        self.pos += self.vel * dt
        self.age += dt
        if (
            self.pos.y < -70
            or self.pos.y > HEIGHT + 70
            or self.pos.x < -70
            or self.pos.x > WIDTH + 70
        ):
            self.alive = False

    def draw(self, surface: pygame.Surface) -> None:
        x, y = int(self.pos.x), int(self.pos.y)
        if self.friendly:
            pygame.draw.ellipse(
                surface,
                (90, 238, 255),
                pygame.Rect(x - 4, y - 14, 8, 28),
            )
            pygame.draw.ellipse(
                surface,
                (238, 255, 255),
                pygame.Rect(x - 2, y - 10, 4, 17),
            )
        else:
            glow = pygame.Surface((26, 26), pygame.SRCALPHA)
            pygame.draw.circle(glow, (*self.color, 46), (13, 13), 12)
            surface.blit(glow, (x - 13, y - 13))
            pygame.draw.circle(surface, self.color, (x, y), max(3, int(self.radius)))
            pygame.draw.circle(surface, (255, 224, 180), (x, y), max(1, int(self.radius * 0.4)))


@dataclass
class Particle:
    pos: pygame.Vector2
    vel: pygame.Vector2
    color: tuple[int, int, int]
    size: float
    ttl: float
    total: float

    def update(self, dt: float) -> bool:
        self.ttl -= dt
        self.pos += self.vel * dt
        self.vel *= max(0.0, 1.0 - dt * 2.2)
        return self.ttl > 0

    def draw(self, surface: pygame.Surface) -> None:
        alpha = int(255 * max(0.0, self.ttl / max(0.001, self.total)))
        radius = max(1, int(self.size * (0.5 + self.ttl / max(0.001, self.total))))
        glow = pygame.Surface((radius * 4, radius * 4), pygame.SRCALPHA)
        pygame.draw.circle(glow, (*self.color, max(12, alpha // 3)), (radius * 2, radius * 2), radius * 2)
        pygame.draw.circle(glow, (*self.color, alpha), (radius * 2, radius * 2), radius)
        surface.blit(glow, (int(self.pos.x) - radius * 2, int(self.pos.y) - radius * 2))


@dataclass
class FloatingText:
    pos: pygame.Vector2
    text: str
    color: tuple[int, int, int]
    ttl: float = 0.65

    def update(self, dt: float) -> bool:
        self.ttl -= dt
        self.pos.y -= 36 * dt
        return self.ttl > 0


class Enemy:
    def __init__(
        self,
        spec: EnemySpec,
        difficulty: DifficultySnapshot,
        position: tuple[float, float],
        rng: random.Random,
    ) -> None:
        self.spec = spec
        self.difficulty = difficulty
        self.pos = pygame.Vector2(position)
        self.start_x = self.pos.x
        self.health = spec.health * difficulty.health_multiplier
        self.max_health = self.health
        self.age = 0.0
        self.shot_timer = rng.uniform(0.7, max(0.75, spec.fire_interval))
        self.burst_timer = 0.0
        self.burst_remaining = 0
        self.flash = 0.0
        self.alive = True
        self.radius = 45 if spec.elite else 28

    def update(
        self,
        dt: float,
        player_pos: pygame.Vector2,
    ) -> list[Bullet]:
        if not self.alive:
            return []
        self.age += dt
        self.flash = max(0.0, self.flash - dt)
        speed = self.spec.speed * self.difficulty.speed_multiplier
        self.pos.y += speed * dt

        if self.spec.movement == "sine":
            target = self.start_x + math.sin(self.age * 2.1) * 110
            self.pos.x += (target - self.pos.x) * min(1.0, dt * 4.0)
        elif self.spec.movement == "curve":
            target = self.start_x + math.sin(self.age * 1.35 + self.start_x * 0.01) * 150
            self.pos.x += (target - self.pos.x) * min(1.0, dt * 3.2)
        elif self.spec.movement == "tracking":
            self.pos.x += (
                max(-1.0, min(1.0, (player_pos.x - self.pos.x) / 80.0))
                * speed
                * 0.42
                * dt
            )
        self.pos.x = max(45, min(WIDTH - 45, self.pos.x))

        if self.pos.y > HEIGHT + 90:
            self.alive = False
            return []

        result: list[Bullet] = []
        self.shot_timer -= dt
        self.burst_timer -= dt
        if self.burst_remaining > 0 and self.burst_timer <= 0:
            result.append(self._aimed_bullet(player_pos))
            self.burst_remaining -= 1
            self.burst_timer = 0.14
        elif self.shot_timer <= 0 and 30 < self.pos.y < HEIGHT - 100:
            interval = max(0.3, self.spec.fire_interval / self.difficulty.fire_rate_multiplier)
            self.shot_timer = interval
            if self.spec.attack == "burst":
                self.burst_remaining = 3
                self.burst_timer = 0
            elif self.spec.attack == "spread":
                count = 5 if self.difficulty.pattern_complexity >= 2 else 3
                result.extend(self._spread_bullets(player_pos, count, 34))
            else:
                result.append(self._aimed_bullet(player_pos))
        return result

    def _aimed_bullet(self, target: pygame.Vector2) -> Bullet:
        direction = target - self.pos
        if direction.length_squared() < 0.001:
            direction = pygame.Vector2(0, 1)
        else:
            direction = direction.normalize()
        return self._bullet(direction)

    def _spread_bullets(
        self,
        target: pygame.Vector2,
        count: int,
        spread: float,
    ) -> list[Bullet]:
        direction = target - self.pos
        direction = direction.normalize() if direction.length_squared() > 0.001 else pygame.Vector2(0, 1)
        if count <= 1:
            return [self._bullet(direction)]
        return [
            self._bullet(direction.rotate(-spread / 2 + spread * i / (count - 1)))
            for i in range(count)
        ]

    def _bullet(self, direction: pygame.Vector2) -> Bullet:
        return Bullet(
            self.pos + pygame.Vector2(0, 24),
            direction * self.spec.bullet_speed * self.difficulty.bullet_speed_multiplier,
            self.spec.bullet_damage * self.difficulty.enemy_damage_multiplier,
            False,
            6 if self.spec.elite else 5,
            (255, 65, 45) if not self.spec.elite else (220, 80, 255),
        )

    def take_damage(self, amount: float) -> bool:
        if not self.alive:
            return False
        self.health -= max(0.0, amount)
        self.flash = 0.07
        if self.health <= 0:
            self.alive = False
            return True
        return False


class Boss:
    MAX_HEALTH = 36_000.0

    def __init__(self) -> None:
        self.pos = pygame.Vector2(WIDTH / 2, -120)
        self.health = self.MAX_HEALTH
        self.phase = 0
        self.phase_elapsed = 0.0
        self.entrance_elapsed = 0.0
        self.entering = True
        self.shot_timer = 0.8
        self.attack_sequence = 0
        self.summon_timer = 5.0
        self.transition_pause = 0.0
        self.flash = 0.0
        self.radius = 75
        self.alive = True

    @property
    def normalized_health(self) -> float:
        return max(0.0, self.health / self.MAX_HEALTH)

    def update(
        self,
        dt: float,
        player_pos: pygame.Vector2,
    ) -> tuple[list[Bullet], bool, int | None]:
        if not self.alive:
            return [], False, None
        self.flash = max(0.0, self.flash - dt)
        if self.entering:
            self.entrance_elapsed += dt
            t = min(1.0, self.entrance_elapsed / 1.8)
            eased = 1.0 - (1.0 - t) ** 3
            self.pos.y = -120 + (112 + 120) * eased
            if t >= 1.0:
                self.entering = False
            return [], False, None

        previous_phase = self.phase
        if self.normalized_health <= 0.33:
            self.phase = 2
        elif self.normalized_health <= 0.66:
            self.phase = 1
        else:
            self.phase = 0
        changed = self.phase + 1 if self.phase != previous_phase else None
        if changed:
            self.phase_elapsed = 0.0
            self.attack_sequence = 0
            self.transition_pause = 0.75

        configs = (
            (1.05, 330.0, 14.0, 1.8),
            (0.68, 390.0, 16.0, 2.6),
            (0.46, 450.0, 18.0, 3.2),
        )
        fire_interval, speed, damage, lateral = configs[self.phase]
        self.phase_elapsed += dt
        self.pos.x = WIDTH / 2 + math.sin(self.phase_elapsed * lateral * 0.55) * (WIDTH / 2 - 150)
        self.transition_pause = max(0.0, self.transition_pause - dt)
        if self.transition_pause > 0:
            return [], False, changed

        bullets: list[Bullet] = []
        self.shot_timer -= dt
        if self.shot_timer <= 0:
            self.shot_timer = fire_interval
            aim = player_pos - self.pos
            aim = aim.normalize() if aim.length_squared() > 0.001 else pygame.Vector2(0, 1)
            if self.phase == 0:
                if self.attack_sequence % 2 == 0:
                    bullets.extend(self._arc(aim, 7, 52, speed, damage))
                else:
                    bullets.extend(self._arc(pygame.Vector2(0, 1), 5, 78, speed, damage))
            elif self.phase == 1:
                if self.attack_sequence % 3 == 0:
                    bullets.extend(self._radial(8, self.attack_sequence * 11, speed, damage))
                else:
                    bullets.extend(self._arc(aim, 5, 34, speed, damage))
            else:
                if self.attack_sequence % 2 == 0:
                    bullets.extend(self._radial(10, self.phase_elapsed * 42, speed, damage))
                else:
                    bullets.extend(self._arc(aim, 5, 26, speed, damage))
            self.attack_sequence += 1

        summon = False
        if self.phase == 1:
            self.summon_timer -= dt
            if self.summon_timer <= 0:
                self.summon_timer = 10.0
                summon = True
        return bullets, summon, changed

    def _arc(
        self,
        direction: pygame.Vector2,
        count: int,
        spread: float,
        speed: float,
        damage: float,
    ) -> list[Bullet]:
        return [
            self._bullet(direction.rotate(-spread / 2 + spread * i / max(1, count - 1)), speed, damage)
            for i in range(count)
        ]

    def _radial(
        self,
        count: int,
        offset: float,
        speed: float,
        damage: float,
    ) -> list[Bullet]:
        return [
            self._bullet(pygame.Vector2(0, 1).rotate(offset + i * 360 / count), speed, damage)
            for i in range(count)
        ]

    def _bullet(self, direction: pygame.Vector2, speed: float, damage: float) -> Bullet:
        return Bullet(
            self.pos + pygame.Vector2(0, 48),
            direction * speed,
            damage,
            False,
            7,
            (255, 50, 40) if self.phase != 1 else (255, 80, 210),
        )

    def take_damage(self, amount: float) -> bool:
        if not self.alive or self.entering:
            return False
        self.health -= max(0.0, amount)
        self.flash = 0.06
        if self.health <= 0:
            self.health = 0
            self.alive = False
            return True
        return False


@dataclass
class Pickup:
    kind: str
    pos: pygame.Vector2
    color: tuple[int, int, int]
    age: float = 0.0
    alive: bool = True
    radius: float = 20

    def update(self, dt: float) -> None:
        self.age += dt
        self.pos.y += 100 * dt
        self.pos.x += math.sin(self.age * 3.1) * 20 * dt
        if self.pos.y > HEIGHT + 40:
            self.alive = False


@dataclass
class Wingman:
    side: int
    remaining: float
    pos: pygame.Vector2
    fire_timer: float = 0.0

    def update(self, dt: float, player_pos: pygame.Vector2) -> list[Bullet]:
        self.remaining -= dt
        target = player_pos + pygame.Vector2(self.side * 74, 34)
        self.pos += (target - self.pos) * min(1.0, dt * 8.0)
        self.fire_timer -= dt
        if self.fire_timer > 0 or self.remaining <= 0:
            return []
        self.fire_timer = 0.35
        return [
            Bullet(
                self.pos + pygame.Vector2(0, -18),
                pygame.Vector2(0, -820),
                7.5,
                True,
                5,
                (90, 225, 255),
            )
        ]
