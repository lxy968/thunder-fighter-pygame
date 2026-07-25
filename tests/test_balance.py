import pytest

from neon_sortie.balance import (
    AIRCRAFT,
    BOSS_TIME,
    TACTICAL_SKILLS,
    WAVES,
    difficulty_at,
    laser_boss_damage_cap,
    laser_tick_power,
    laser_upgrade_multiplier,
    theoretical_laser_damage,
)


def test_three_aircraft_have_distinct_main_skills() -> None:
    assert len(AIRCRAFT) == 3
    assert {aircraft.skill_type for aircraft in AIRCRAFT} == {
        "interceptor",
        "laser",
        "overdrive",
    }
    assert all(aircraft.name and aircraft.skill_name for aircraft in AIRCRAFT)


def test_tactical_strength_and_cooldown_increase_together() -> None:
    assert len(TACTICAL_SKILLS) == 3
    for skill in TACTICAL_SKILLS:
        strengths = [tier.strength for tier in skill.tiers]
        cooldowns = [tier.cooldown for tier in skill.tiers]
        assert strengths == sorted(strengths)
        assert cooldowns == sorted(cooldowns)


def test_hundred_second_pressure_wall_is_smoothed() -> None:
    snapshot = difficulty_at(100)
    assert 8 <= snapshot.max_normal_enemies <= 10
    assert snapshot.max_elite_enemies == 1
    assert 1.6 <= snapshot.health_multiplier <= 1.8
    assert 1.2 <= snapshot.speed_multiplier <= 1.35
    assert snapshot.elite_chance < 0.09


def test_wave_warning_gap_and_late_wave_split() -> None:
    assert len(WAVES) == 7
    assert WAVES[3].start + WAVES[3].duration == 97
    assert WAVES[4].start == 100
    assert WAVES[4].count == 24
    assert WAVES[4].group_size == 3
    assert WAVES[-1].start + WAVES[-1].duration == BOSS_TIME


def test_laser_ramps_and_boss_cap_prevents_burst_kill() -> None:
    assert laser_tick_power(0.1) == 18
    assert laser_tick_power(0.5) == 34
    assert laser_upgrade_multiplier(2.2) == pytest.approx(1.78)
    assert laser_boss_damage_cap(36_000) == 900
    assert 250 < theoretical_laser_damage() < 350
    assert theoretical_laser_damage(weapon_upgrade_multiplier=2.2) < 550
