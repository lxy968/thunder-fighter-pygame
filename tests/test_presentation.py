import pygame
from neon_sortie.app import NeonSortieApp
from neon_sortie.entities import Enemy
from neon_sortie.balance import ENEMIES, difficulty_at

def test_feedback_resets_and_does_not_change_scores():
    game = NeonSortieApp(headless=True, save_enabled=False)
    try:
        game.start_run()
        spec = next(iter(ENEMIES.values()))
        enemy = Enemy(spec, difficulty_at(0), (640, 180), game.rng)
        game._enemy_killed(enemy)
        assert game.score == spec.score
        assert game.streak == 1 and game.streak_time > 0
        assert game.impact_rings and game.floating_texts
        game._enemy_killed(enemy)
        assert game.score == 2 * spec.score and game.streak == 2
        game.start_run()
        assert game.streak == 0 and not game.impact_rings
    finally:
        game.close()


def test_focus_loss_freezes_combat_until_explicit_resume():
    game = NeonSortieApp(headless=True, save_enabled=False)
    try:
        game.start_run()
        game.player.dragging = True
        game.activate_tactical_skill()
        cooldown = game.player.tactical_cooldown
        pygame.event.post(pygame.event.Event(pygame.WINDOWFOCUSLOST))
        game.handle_events()
        assert game.state == "paused" and not game.player.dragging
        pygame.event.post(pygame.event.Event(pygame.WINDOWFOCUSGAINED))
        game.handle_events()
        game.update(0.2)
        assert game.state == "paused" and game.elapsed == 0
        assert game.player.tactical_cooldown == cooldown
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
        game.handle_events()
        game.update(0.02)
        assert game.elapsed > 0 and game.player.tactical_cooldown < cooldown
    finally:
        game.close()


def test_keyboard_loadout_does_not_fire_while_confirming():
    game = NeonSortieApp(headless=True, save_enabled=False)
    try:
        for key in (pygame.K_RETURN, pygame.K_RIGHT, pygame.K_3, pygame.K_UP, pygame.K_SPACE):
            pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=key))
        game.handle_events()
        assert game.player.spec.ident == "comet"
        assert (game.selected_tactical, game.selected_intensity) == (2, 2)
        game._apply_polled_skill_state(False, True)
        assert game.player.main_ready
        game._apply_polled_skill_state(False, False)
        game._apply_polled_skill_state(False, True)
        assert not game.player.main_ready
    finally:
        game.close()


def test_debrief_survives_damage_and_resets_on_retry():
    game = NeonSortieApp(headless=True, save_enabled=False)
    try:
        game.start_run()
        for _ in range(2):
            game._enemy_killed(Enemy(ENEMIES["scout"], difficulty_at(0), (640, 180), game.rng))
        game.damage_player(1000)
        game.update(0.01)
        assert game.state == "result" and game.new_record
        assert game.streak == 0 and game.best_streak == game.destroyed == 2
        game.draw()
        game._handle_key_down(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
        assert game.best_streak == game.destroyed == game.score == game.shake_remaining == 0
        assert not game.new_record and game.high_score == 2 * ENEMIES["scout"].score
        game.finish_run(True)
        game.draw()
        assert game.result_victory and not game.new_record
    finally:
        game.close()
