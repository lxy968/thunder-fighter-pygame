from __future__ import annotations

from dataclasses import dataclass
from math import pow
from typing import Final


Color = tuple[int, int, int]


@dataclass(frozen=True)
class AircraftSpec:
    ident: str
    name: str
    description: str
    max_health: float
    move_speed: float
    damage_multiplier: float
    skill_type: str
    skill_name: str
    skill_description: str
    skill_cooldown: float
    skill_duration: float
    primary: Color
    secondary: Color
    sprite: str
    hit_radius: float


@dataclass(frozen=True)
class TacticalTier:
    name: str
    strength: float
    cooldown: float


@dataclass(frozen=True)
class TacticalSpec:
    ident: str
    name: str
    description: str
    skill_type: str
    color: Color
    tiers: tuple[TacticalTier, TacticalTier, TacticalTier]


@dataclass(frozen=True)
class EnemySpec:
    ident: str
    name: str
    health: float
    speed: float
    score: int
    movement: str
    attack: str
    contact_damage: float
    bullet_damage: float
    fire_interval: float
    bullet_speed: float
    color: Color
    sprite: str
    elite: bool = False


@dataclass(frozen=True)
class WaveSpec:
    start: float
    duration: float
    enemy_id: str
    count: int
    spacing: float
    group_size: int
    formation: str


@dataclass(frozen=True)
class DifficultySnapshot:
    stage: str
    stage_name: str
    spawn_interval: float
    max_normal_enemies: int
    max_elite_enemies: int
    elite_chance: float
    health_multiplier: float
    speed_multiplier: float
    fire_rate_multiplier: float
    bullet_speed_multiplier: float
    enemy_damage_multiplier: float
    pattern_complexity: int


AIRCRAFT: Final[tuple[AircraftSpec, ...]] = (
    AircraftSpec(
        "aegis",
        "神盾",
        "均衡型截击机 · 操控稳定 · 适合首次出战",
        100,
        355,
        1.0,
        "interceptor",
        "拦截矩阵",
        "释放拦截脉冲，清除战机周围的敌方子弹。",
        14,
        0,
        (51, 179, 255),
        (217, 242, 255),
        "Player_Aegis.png",
        28,
    ),
    AircraftSpec(
        "comet",
        "彗星",
        "高速型突击机 · 装甲较薄 · 擅长贯穿清线",
        72,
        440,
        0.92,
        "laser",
        "聚能激光",
        "短暂蓄能后发射贯穿激光；对首领有单次伤害上限。",
        14,
        2,
        (38, 235, 242),
        (166, 209, 255),
        "Player_Comet.png",
        24,
    ),
    AircraftSpec(
        "bastion",
        "堡垒",
        "重装型炮艇 · 火力强劲 · 转向和移动较慢",
        145,
        290,
        1.22,
        "overdrive",
        "火力过载",
        "短时间提高伤害与射速，集中倾泻火力。",
        20,
        5,
        (61, 107, 191),
        (199, 219, 240),
        "Player_Bastion.png",
        34,
    ),
)


TACTICAL_SKILLS: Final[tuple[TacticalSpec, ...]] = (
    TacticalSpec(
        "allied-support",
        "友军支援",
        "召唤两架无碰撞僚机，自动跟随并提供协同火力。",
        "support",
        (51, 230, 255),
        (
            TacticalTier("轻量", 4.0, 24.0),
            TacticalTier("标准", 6.0, 32.0),
            TacticalTier("强化", 8.0, 42.0),
        ),
    ),
    TacticalSpec(
        "emergency-invulnerability",
        "紧急无敌",
        "展开相位护盾，期间免疫所有伤害但不影响移动和射击。",
        "invulnerable",
        (140, 107, 255),
        (
            TacticalTier("轻量", 1.5, 24.0),
            TacticalTier("标准", 2.5, 36.0),
            TacticalTier("强化", 3.5, 50.0),
        ),
    ),
    TacticalSpec(
        "field-repair",
        "战地修复",
        "立即按最大耐久比例修复机体；满耐久时不会误触发。",
        "repair",
        (51, 255, 122),
        (
            TacticalTier("轻量", 0.20, 26.0),
            TacticalTier("标准", 0.30, 38.0),
            TacticalTier("强化", 0.40, 52.0),
        ),
    ),
)


ENEMIES: Final[dict[str, EnemySpec]] = {
    "scout": EnemySpec(
        "scout",
        "赤红侦察机",
        28,
        145,
        100,
        "straight",
        "aimed",
        18,
        10,
        2.2,
        300,
        (191, 31, 38),
        "Enemy_Scout.png",
    ),
    "weaver": EnemySpec(
        "weaver",
        "猩红编织者",
        44,
        122,
        160,
        "sine",
        "aimed",
        18,
        10,
        2.2,
        300,
        (158, 20, 41),
        "Enemy_Weaver.png",
    ),
    "hunter": EnemySpec(
        "hunter",
        "灰烬猎手",
        62,
        108,
        220,
        "tracking",
        "burst",
        18,
        10,
        2.2,
        300,
        (107, 31, 33),
        "Enemy_Hunter.png",
    ),
    "elite": EnemySpec(
        "elite",
        "幻影精英",
        310,
        95,
        900,
        "curve",
        "spread",
        28,
        14,
        1.1,
        375,
        (122, 31, 179),
        "Enemy_Elite.png",
        True,
    ),
}


WAVES: Final[tuple[WaveSpec, ...]] = (
    WaveSpec(0, 10, "scout", 5, 1.65, 1, "single"),
    WaveSpec(10, 20, "scout", 18, 1.05, 2, "pair"),
    WaveSpec(30, 35, "weaver", 34, 0.82, 3, "v"),
    WaveSpec(65, 32, "mixed", 40, 0.72, 3, "alternating"),
    WaveSpec(100, 20, "mixed", 24, 0.70, 3, "pair"),
    WaveSpec(120, 25, "mixed", 42, 0.60, 4, "v"),
    WaveSpec(145, 35, "mixed", 60, 0.50, 4, "mixed"),
)

ELITE_TIMES: Final[tuple[float, ...]] = (55.0, 125.0, 160.0)
BOSS_TIME: Final[float] = 180.0


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def difficulty_at(elapsed: float) -> DifficultySnapshot:
    elapsed = max(0.0, elapsed)
    if elapsed < 30:
        stage, name, complexity = "familiarization", "熟悉阶段", 0
    elif elapsed < 90:
        stage, name, complexity = "growth", "成长阶段", 1
    elif elapsed < BOSS_TIME:
        stage, name, complexity = "pressure", "压力阶段", 2
    else:
        stage, name, complexity = "boss", "首领决战", 3

    overall = clamp(elapsed / BOSS_TIME, 0.0, 1.0)
    paced = pow(overall, 1.15)
    eased = paced * paced * (3.0 - 2.0 * paced)
    maximum_enemies = round(3 + (14 - 3) * eased)
    if stage == "familiarization":
        elite_cap = 0
    else:
        elite_cap = 2 if elapsed >= 140 else 1

    return DifficultySnapshot(
        stage=stage,
        stage_name=name,
        spawn_interval=1.6 + (0.36 - 1.6) * eased,
        max_normal_enemies=maximum_enemies,
        max_elite_enemies=elite_cap,
        elite_chance=0.14 * eased if stage != "familiarization" else 0.0,
        health_multiplier=1.0 + (2.35 - 1.0) * eased,
        speed_multiplier=1.0 + (1.55 - 1.0) * eased,
        fire_rate_multiplier=1.0 + (1.8 - 1.0) * eased,
        bullet_speed_multiplier=1.0 + (1.45 - 1.0) * eased,
        enemy_damage_multiplier=0.9 + 0.1 * eased,
        pattern_complexity=complexity,
    )


def active_wave(elapsed: float) -> WaveSpec | None:
    for wave in WAVES:
        if wave.start <= elapsed < wave.start + wave.duration:
            return wave
    return None


def mixed_enemy_id(elapsed: float, random_value: float) -> str:
    """Return the same broad late-game enemy mix as the Unity version."""
    if elapsed < 65:
        return "weaver"
    if elapsed < 100:
        return "hunter" if random_value < 0.30 else "weaver"
    return "hunter" if random_value < 0.48 else ("weaver" if random_value < 0.82 else "scout")


def laser_tick_power(active_elapsed: float) -> float:
    return 18.0 if active_elapsed < 0.4 else 34.0


def laser_upgrade_multiplier(weapon_upgrade_multiplier: float) -> float:
    return 1.0 + (max(1.0, weapon_upgrade_multiplier) - 1.0) * 0.65


def laser_boss_damage_cap(boss_max_health: float) -> float:
    return max(0.0, boss_max_health) * 0.025


def theoretical_laser_damage(
    aircraft_damage: float = 0.92,
    weapon_upgrade_multiplier: float = 1.0,
) -> float:
    # 2 秒技能、0.2 秒一次判定：蓄能段 2 次，满功率段 8 次。
    raw = laser_tick_power(0.1) * 2 + laser_tick_power(0.5) * 8
    return raw * aircraft_damage * laser_upgrade_multiplier(weapon_upgrade_multiplier)
