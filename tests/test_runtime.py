from neon_sortie.app import NeonSortieApp


def test_headless_runtime_starts_and_uses_both_skills() -> None:
    app = NeonSortieApp(headless=True, save_enabled=False)
    try:
        app.selected_aircraft = 1
        app.selected_tactical = 0
        app.start_run()
        assert app.player is not None
        assert app.activate_main_skill()
        assert app.activate_tactical_skill()
        assert len(app.wingmen) == 2
        app.run(max_frames=30, fixed_dt=1 / 60)
        assert app.player.main_cooldown > 0
        assert app.player_bullets
        assert app.state == "playing"
    finally:
        app.close()


def test_pressure_warning_and_boss_transition_are_reachable() -> None:
    app = NeonSortieApp(headless=True, save_enabled=False)
    try:
        app.start_run()
        assert app.player is not None
        app.player.shield_remaining = 999
        app.elapsed = 96.99
        app.update(0.02)
        assert app.pressure_warning_shown
        assert app.warning.kind == "wave"

        app.elapsed = 179.99
        app.update(0.02)
        assert app.boss_sequence_started
        assert app.warning.kind == "boss"
        assert not app.enemies
        assert not app.enemy_bullets

        app.update(2.1)
        assert app.boss is not None
        assert app.boss.alive
    finally:
        app.close()
