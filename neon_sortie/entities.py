from __future__ import annotations

import math
import random
from functools import lru_cache
from dataclasses import dataclass, field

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


@lru_cache(maxsize=32)
def pulse(color, radius, friendly):
    """Precompute antialiased energy rounds. The solid disc is the collision radius."""
    r = int(radius)
    if friendly:
        sprite = pygame.Surface((32, 58), pygame.SRCALPHA)
        for span in range(14, 0, -1):
            pygame.draw.ellipse(
                sprite,
                (*color, round(110 * (1 - span / 15) ** 2)),
                (16 - span, 14 - span, 2 * span, 24 + 2 * span),
            )
        pygame.draw.line(sprite, color, (16, 12), (16, 33), 5)
        pygame.draw.line(sprite, (238, 255, 255), (16, 12), (16, 31), 3)
        return sprite
    size = 3 * r + 6
    core = 4 * size
    sprite = pygame.Surface((core * 2, core * 2), pygame.SRCALPHA)
    for j in range(core, 4 * r + 2, -1):
        alpha = int(173 * ((core - j) / (core - 4 * r - 2)) ** 2.8)
        pygame.draw.circle(sprite, (*color, alpha), (core, core), j)
    pygame.draw.circle(sprite, (73, 18, 36, 196), (core, core), 4 * r + 3)
    pygame.draw.circle(sprite, color, (core, core), 4 * r)
    pygame.draw.circle(sprite, (255, 250, 217), (core, core), round(2.6 * r))
    return pygame.transform.smoothscale(sprite, (2 * size, 2 * size))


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
    grazed: bool = False
    homing: bool = False
    near: bool = False
    previous: pygame.Vector2 = field(init=False)

    def __post_init__(self) -> None:
        self.previous = self.pos.copy()

    def track(self, dt: float, targets: list[pygame.Vector2]) -> None:
        if not self.homing or not targets:
            return
        target = min(targets, key=self.pos.distance_squared_to)
        delta = target - self.pos
        if delta.length_squared():
            angle = (self.vel.angle_to(delta) + 180) % 360 - 180
            self.vel.rotate_ip(max(-490 * dt, min(490 * dt, angle)))

    def update(self, dt: float) -> None:
        self.previous.update(self.pos)
        self.pos += self.vel * dt
        self.age += dt
        if (
            self.age > 10
            or self.pos.y < -70
            or self.pos.y > HEIGHT + 70
            or self.pos.x < -70
            or self.pos.x > WIDTH + 70
        ):
            self.alive = False

    def draw(self, surface: pygame.Surface) -> None:
        x, y = int(self.pos.x), int(self.pos.y)
        if self.homing:
            tail = self.pos - self.vel.normalize() * 36
            pygame.draw.line(surface, (255, 99, 27), tail, self.pos, 5)
            pygame.draw.line(surface, (255, 232, 142), tail.lerp(self.pos, 0.4), self.pos, 3)
            pygame.draw.circle(surface, (255, 252, 213), self.pos, 5)
        else:
            art = pulse(self.color, self.radius, self.friendly)
            surface.blit(art, art.get_rect(center=(x, y + 7 if self.friendly else y)))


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
            self.pos.x += max(-1.0, min(1.0, (player_pos.x - self.pos.x) / 80.0)) * speed * 0.42 * dt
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
        return [self._bullet(direction.rotate(-spread / 2 + spread * i / (count - 1))) for i in range(count)]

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


@dataclass
class Rail:
    """The guide, impact test and live beam share the same two endpoints."""

    side: int
    origin: pygame.Vector2
    end: pygame.Vector2
    age: float = 0.0
    CHARGE = 1.18
    FIRE = 0.46
    HALF_WIDTH = 15

    @property
    def firing(self) -> bool:
        return self.CHARGE <= self.age < self.CHARGE + self.FIRE

    def hits(self, point: pygame.Vector2, radius: float) -> bool:
        if not self.firing:
            return False
        axis = self.end - self.origin
        along = max(0.0, min(1.0, (point - self.origin).dot(axis) / axis.length_squared()))
        return circles_overlap(point, radius, self.origin + axis * along, self.HALF_WIDTH)


class Boss:
    MAX_HEALTH = 18000.0
    DRILL_HEALTH = 6800.0
    POD_HP = 380.0
    TITLES = ("星芒扇阵", "涡旋星环", "交叉封锁")

    def __init__(self, *, practice: bool = False) -> None:
        self.pos = pygame.Vector2(WIDTH / 2, -120)
        self.max_health = self.DRILL_HEALTH if practice else self.MAX_HEALTH
        self.health = self.max_health
        self.pods = {-1: self.POD_HP, 1: self.POD_HP}
        self.rails: list[Rail] = []
        self.rail_delay = 3.2
        self.just_locked = self.just_fired = False
        self.motion = 0.0
        self.phase = 0
        self.phase_elapsed = 0.0
        self.entrance_elapsed = 0.0
        self.entering = True
        self.shot_timer = 0.32
        self.attack_sequence = 0
        self.summon_timer = 5.0
        self.transition_pause = 0.0
        self.flash = 0.0
        self.radius = 59
        self.alive = True

    def pod_position(self, side: int) -> pygame.Vector2:
        return self.pos + pygame.Vector2(side * 138, 17)

    def damage_pod(self, side: int, damage: float) -> bool:
        if self.entering or not self.alive or not self.pods[side]:
            return False
        self.pods[side] = max(0, self.pods[side] - max(0, damage))
        if self.pods[side] > 0:
            return False
        self.rails = [rail for rail in self.rails if rail.side != side]
        return True

    @property
    def normalized_health(self) -> float:
        return max(0.0, self.health / self.max_health)

    def _lock_rails(self, player_pos: pygame.Vector2) -> None:
        for side, hp in self.pods.items():
            if hp <= 0:
                continue
            origin = self.pod_position(side)
            # Bracket the current player position. Never retarget after locking.
            aim = pygame.Vector2(player_pos.x + side * 56, max(origin.y + 200, player_pos.y))
            end = origin + (aim - origin) * ((HEIGHT + 40 - origin.y) / (aim.y - origin.y))
            self.rails.append(Rail(side, origin, end))
        self.just_locked = bool(self.rails)
        self.rail_delay = (5.6, 4.7, 3.8)[self.phase]

    def update(self, dt: float, player_pos: pygame.Vector2) -> tuple[list[Bullet], bool, int | None]:
        self.just_locked = self.just_fired = False
        if not self.alive:
            return [], False, None
        self.flash = max(0.0, self.flash - dt)
        if self.entering:
            self.entrance_elapsed += dt
            t = min(1.0, self.entrance_elapsed / 1.8)
            self.pos.y = -120 + 322 * (1 - (1 - t) ** 3)
            self.entering = t < 1
            return [], False, None

        phase = int(self.normalized_health <= 0.66) + int(self.normalized_health <= 0.33)
        if phase != self.phase:
            self.phase = phase
            self.phase_elapsed = 0.0
            self.attack_sequence = 0
            self.transition_pause = 1.0
            self.shot_timer = 0.1
            self.rails.clear()
            self.rail_delay = 3.4
            return [], False, phase + 1

        self.transition_pause = max(0.0, self.transition_pause - dt)
        if self.transition_pause > 0:
            return [], False, None
        self.phase_elapsed += dt
        self.rail_delay -= dt
        if self.rails:
            for rail in self.rails:
                charging = not rail.firing
                rail.age += dt
                if charging and rail.firing:
                    self.just_fired = True
            self.rails = [r for r in self.rails if r.age < r.CHARGE + r.FIRE]
        elif self.rail_delay <= 0:
            self._lock_rails(player_pos)
        else:
            # Only the movement clock stops during a lock. Keep it continuous across phases.
            self.motion += dt * (0.62 + 0.14 * phase)
            self.pos.update(640 + math.sin(self.motion) * 295, 189 + 13 * math.cos(self.motion * 2))

        bullets: list[Bullet] = []
        self.shot_timer -= dt
        if self.shot_timer <= 0:
            self.shot_timer += (0.68, 0.25, 0.42)[phase]
            n = self.attack_sequence
            base = self.pos + (0, 51)
            aim = player_pos - base
            aim = aim.normalize() if aim.length_squared() else pygame.Vector2(0, 1)
            if phase == 0:
                # Alternating gaps between the two fans.
                for i in range(-8, 9):
                    direction = pygame.Vector2(0, 1).rotate(i * 10 + (n % 2) * 5)
                    bullets.append(self._bullet(base, direction, 208, 10))
                if n % 3 == 2:
                    bullets.extend(self._fan(base, aim, 3, 17, 310))
            elif phase == 1:
                for i in range(9):
                    direction = pygame.Vector2(0, 1).rotate(i * 40 + n * 9)
                    bullets.append(self._bullet(base, direction, 214, 11))
                if n % 5 == 0:
                    bullets.extend(self._fan(base, aim, 3, 24, 315))
            else:
                for side in (-1, 1):
                    nozzle = self.pos + (side * 53, 24)
                    axis = pygame.Vector2(0, 1).rotate(side * (24 + 19 * math.sin(n * 0.65)))
                    bullets.extend(self._fan(nozzle, axis, 7, 86, 226 + (n % 2) * 33))
                if n % 4 == 0:
                    bullets.extend(self._fan(base, aim, 3, 30, 330))
            self.attack_sequence += 1

        summon = False
        if self.phase == 1:
            self.summon_timer -= dt
            if self.summon_timer <= 0:
                self.summon_timer = 10.0
                summon = True
        return bullets, summon, None

    def _fan(self, pos, direction, count, spread, speed) -> list[Bullet]:
        return [
            self._bullet(
                pos, direction.rotate(-spread / 2 + spread * i / (count - 1)), speed, 12, (255, 146, 51)
            )
            for i in range(count)
        ]

    def _bullet(self, pos, direction, speed, damage, color=None) -> Bullet:
        tint = color or ((255, 54, 97) if self.phase != 1 else (222, 83, 255))
        return Bullet(pos.copy(), direction * speed, damage, False, 6, tint)

    def take_damage(self, amount: float) -> bool:
        if not self.alive or self.entering:
            return False
        self.health = max(0.0, self.health - max(0.0, amount))
        self.flash = 0.06
        if self.health == 0:
            self.alive = False
            self.rails.clear()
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
