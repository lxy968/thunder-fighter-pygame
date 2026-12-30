from collections import defaultdict
from unittest.mock import patch

import pygame
import pytest

from neon_sortie import arcade
from neon_sortie.app import NeonSortieApp
from neon_sortie.entities import Boss, Bullet, Rail

V = pygame.Vector2


@pytest.fixture
def game():
    app = NeonSortieApp(headless=True, save_enabled=False)
    try:
        yield app
    finally:
        app.close()


def key(app, code):
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=code))
    app.handle_events()


def click(app, where):
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=where))
    app.handle_events()


def shot(p, x=30, distance=100):
    b = Bullet(p.pos + (x, -50), V(0, distance), 12, False, 6, (255, 0, 0))
    b.update(1)
    return b


def test_drill_from_hangar_and_retries_preserve_records(game):
    click(game, arcade.DRILL.center)
    assert game.practice and game.boss_sequence_started and game.player.projectile_count == 3
    game.draw()
    for _ in range(50):
        game.update(1 / 60)
    assert game.boss and game.boss.max_health == Boss.DRILL_HEALTH
    assert not game.enemies and not game.pressure_warning_shown
    game.score = 45000
    with patch.object(game, "_save_high_score") as save:
        game.finish_run(True)
        save.assert_not_called()
    assert not game.new_record and game.high_score == 0
    key(game, pygame.K_RETURN)
    assert game.practice and game.score == 0
    key(game, pygame.K_ESCAPE)
    click(game, (640, 445))
    assert game.practice and game.state == "playing"
    key(game, pygame.K_ESCAPE)
    click(game, (640, 530))
    key(game, pygame.K_RETURN)
    key(game, pygame.K_RETURN)
    assert not game.practice and game.player.projectile_count == 1


def test_drill_keeps_the_selected_loadout(game):
    key(game, pygame.K_RETURN)
    key(game, pygame.K_LEFT)
    key(game, pygame.K_3)
    click(game, arcade.PRACTICE.center)
    assert game.practice and game.player.spec.ident == "bastion"
    assert game.selected_tactical == 2


def test_focus_controls_speed_spread_and_impact_radius(game):
    key(game, pygame.K_b)
    p = game.player
    normal = p.fire(0.02)
    with patch.object(
        pygame.key, "get_pressed", return_value=defaultdict(bool, {pygame.K_RSHIFT: True, pygame.K_RIGHT: True})
    ):
        game._update_player_movement(0.1)
    assert p.core_radius == 7
    assert p.pos.x - p.old_pos.x == pytest.approx(0.044 * p.spec.move_speed * p.move_multiplier)
    assert abs(p.fire(0.2)[0].vel.x) < abs(normal[0].vel.x)
    p.old_pos.update(p.pos)
    game._incoming(shot(p, 17))
    assert p.grazes == 1 and p.health_normalized == 1
    p.focus = False
    game._incoming(shot(p, 17))
    assert p.grazes == 1 and p.health_normalized < 1


def test_grazes_require_exit_and_can_only_score_once(game):
    game.start_run()
    p = game.player
    b = shot(p, 27, 50)
    game._incoming(b)
    assert b.near and not b.grazed and p.grazes == 0
    b.update(1)
    game._incoming(b)
    game._incoming(b)
    assert b.grazed and p.grazes == 1 and game.score == 50
    p.shield_remaining = 1.0
    blocked = shot(p)
    game._incoming(blocked)
    p.shield_remaining = 0
    game._incoming(blocked)
    assert p.grazes == 1
    for _ in range(4):
        game._incoming(shot(p))
    assert p.surge == 4 and p.charge == 0 and p.projectile_count == 3
    assert len(p.fire(0.05)) == 3 and p.fire_timer == pytest.approx(0.14 / 1.5)
    p.update_timers(4.0)
    assert p.projectile_count == 1 and game.score == 250


def test_swept_drag_through_bullet_is_a_hit(game):
    game.start_run()
    p = game.player
    b = shot(p, 0, 50)
    b.previous.update(b.pos)
    p.old_pos.x -= 135
    p.pos.x += 135
    game._incoming(b)
    assert not b.alive and p.health == 88 and p.grazes == 0


def test_upgrade_freezes_game_and_can_stack_or_repair(game):
    game.start_run()
    p = game.player
    p.health = 52
    for n, threshold in enumerate(arcade.THRESHOLDS):
        game.destroyed = threshold
        game.update(0.01)
        assert game.state == "upgrade"
        before = (game.elapsed, p.fire_timer, p.hit_invulnerability)
        game.draw()
        game.update(5)
        assert (game.elapsed, p.fire_timer, p.hit_invulnerability) == before
        if n == 0:
            click(game, arcade.CHOICES[2].center)
            assert p.health == 82
        else:
            key(game, pygame.K_1)
        assert game.state == "playing"
    assert p.mods == [2, 0, 1] and p.projectile_count == 3
    assert p.damage_upgrade_multiplier == pytest.approx(1.16)
    p.hit_invulnerability = 0
    game._incoming(shot(p))
    assert p.health == 84
    game.start_run()
    assert game.player.mods == [0, 0, 0]


def test_homing_salvo_tracks_nearest_target_and_respects_timer(game):
    game.start_run()
    game.destroyed = arcade.THRESHOLDS[0]
    game.update(0.01)
    key(game, pygame.K_2)
    p = game.player
    missiles = [b for b in p.fire(0.3) if b.homing]
    assert len(missiles) == 2
    assert not any(b.homing for b in p.fire(0.3))
    b = missiles[0]
    old = b.vel.copy()
    b.track(0.1, [b.pos + (-300, 0), b.pos + (30, 0)])
    assert b.vel.x > old.x and b.vel.length() == pytest.approx(old.length())


def test_oblique_rail_damage_matches_guide_and_expires():
    rail = Rail(-1, V(150, 120), V(790, 760))
    center = rail.origin.lerp(rail.end, 0.45)
    assert not rail.hits(center, 7)
    rail.age = rail.CHARGE
    normal = (rail.end - rail.origin).normalize().rotate(90)
    assert rail.hits(center + normal * 21, 7)
    assert not rail.hits(center + normal * 23, 7)
    assert not rail.hits(rail.origin + (-33, -33), 7)
    rail.age += rail.FIRE
    assert not rail.hits(center, 7)


def test_ray_lock_and_targeted_pod_destruction(game):
    game.start_run(practice=True)
    b = game.boss = Boss(practice=True)
    b.update(1.81, game.player.pos)
    b.rail_delay = 0
    b.update(0.01, game.player.pos)
    assert b.just_locked and len(b.rails) == 2
    end = b.rails[1].end.copy()
    b.update(0.5, V(200, 500))
    assert b.rails[1].end == end
    game.player_bullets.append(Bullet(b.pod_position(-1), V(), 500, True, 5, (0, 255, 0)))
    game._handle_collisions()
    assert game.score == 750 and b.pods[-1] == 0 and b.normalized_health == 1
    assert len(b.rails) == 1 and b.rails[0].side == 1
    b.update(0.7, V(1100, 555))
    assert b.just_fired and b.rails[0].end == end
    game.draw()
    b.update(0.5, game.player.pos)
    assert not b.rails


def test_phase_transitions_cancel_pending_attacks(game):
    game.start_run(practice=True)
    b = game.boss = Boss(practice=True)
    b.update(2, game.player.pos)
    for phase in (1, 2):
        b._lock_rails(game.player.pos)
        game.enemy_bullets.append(shot(game.player))
        b.take_damage(b.max_health * 0.34)
        game._update_entities(0.01)
        assert b.phase == phase and not game.enemy_bullets and not b.rails
        assert b.transition_pause > 0 and not b.update(0.5, game.player.pos)[0]
        assert len(b.update(0.65, game.player.pos)[0]) >= 9


def test_boss_explosion_freezes_flight_time_and_scores_once(game):
    game.start_run()
    b = game.boss = Boss()
    b.update(2, game.player.pos)
    game.player_bullets.append(Bullet(b.pos.copy(), V(), b.max_health, True, 5, (0, 255, 0)))
    game._handle_collisions()
    assert game.state == "breakup" and game.high_score == 10000
    for _ in range(18):
        game.update(0.1)
        game.draw()
    assert game.elapsed == 0 and game.state == "result" and game.result_victory
    assert game.score == 10000


def test_rendering_same_tick_does_not_change_the_frame(game):
    game.start_run(practice=True)
    game.player.main_active = 2
    game.add_shake(8, 0.2)
    with patch.object(pygame.time, "get_ticks", side_effect=[0, 100, 700, 1100]):
        game.draw()
        first = pygame.image.tobytes(game.screen, "RGB")
        game.draw()
        assert pygame.image.tobytes(game.screen, "RGB") == first


def test_click_every_hangar_choice_and_fly_the_selected_configuration(game):
    click(game, arcade.START.center)
    assert game.state == "selection"
    for index, box in enumerate(arcade.PLANES):
        click(game, box.center)
        click(game, arcade.TACTICS[index].center)
        click(game, arcade.TIERS[index].center)
        game.draw()
        assert (game.selected_aircraft, game.selected_tactical, game.selected_intensity) == (index,) * 3
    click(game, arcade.LAUNCH.center)
    assert not game.practice and game.player.spec.ident == "bastion"
    game.player.health = 30
    click(game, arcade.CONTROLS[0].center)
    assert game.player.health == 88
    click(game, arcade.CONTROLS[1].center)
    assert game.player.main_active > 0
    click(game, arcade.PAUSE.center)
    assert game.state == "paused"


def test_replay_and_exit_hitboxes_follow_new_debrief(game):
    key(game, pygame.K_b)
    game.finish_run(False)
    game.draw()
    click(game, arcade.RETRY.center)
    assert game.practice and game.state == "playing"
    game.finish_run(True)
    click(game, arcade.LEAVE.center)
    assert game.state == "menu"
    click(game, arcade.START.center)
    click(game, arcade.BACK.center)
    assert game.state == "menu"


def test_scaled_window_uses_letterboxed_menu_coordinates(game):
    game.screen = pygame.display.set_mode((960, 600))
    game.draw()
    assert game._viewport == pygame.Rect(0, 30, 960, 540)

    def pick(box):
        click(game, (round(box.centerx * 0.75), 30 + round(box.centery * 0.75)))
        game.draw()

    click(game, (120, 6))
    assert game.state == "menu"
    pick(arcade.START)
    pick(arcade.PLANES[1])
    pick(arcade.TACTICS[2])
    pick(arcade.PRACTICE)
    assert game.practice and game.player.spec.ident == "comet" and game.selected_tactical == 2


def test_atmosphere_transition_is_deterministic_and_never_reuses_alpha(game):
    game.start_run()
    for t in (75.0, 149.0, 180.0):
        game.elapsed = t
        game.draw()
        before = pygame.image.tobytes(game.screen, "RGB")
        game.draw()
        assert pygame.image.tobytes(game.screen, "RGB") == before
        assert all(s.get_alpha() is None for s in game.hangar.terrain)
