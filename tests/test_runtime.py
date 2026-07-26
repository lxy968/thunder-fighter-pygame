import pygame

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


def test_repair_accepts_lowercase_uppercase_and_physical_q_scancode() -> None:
    app = NeonSortieApp(headless=True, save_enabled=False)
    try:
        cases = (
            {"key": pygame.K_q, "unicode": "q", "scancode": pygame.KSCAN_Q},
            {
                "key": pygame.K_q,
                "unicode": "Q",
                "scancode": pygame.KSCAN_Q,
                "mod": pygame.KMOD_SHIFT,
            },
            {"key": pygame.K_UNKNOWN, "unicode": "", "scancode": pygame.KSCAN_Q},
        )
        for event_values in cases:
            app.selected_tactical = 2
            app.selected_intensity = 1
            app.start_run()
            assert app.player is not None
            app.player.health = 60
            event = pygame.event.Event(pygame.KEYDOWN, **event_values)
            assert app._is_tactical_key_event(event)
            app._handle_key_down(event)
            assert app.player.health == 90
            assert app.player.tactical_cooldown == 38
    finally:
        app.close()


def test_polled_q_and_clickable_skill_icon_activate_repair() -> None:
    app = NeonSortieApp(headless=True, save_enabled=False)
    try:
        app.selected_tactical = 2
        app.start_run()
        assert app.player is not None
        app.player.health = 60
        app._apply_polled_skill_state(True, False)
        assert app.player.health == 90
        assert app.q_poll_latched

        app.start_run()
        app.player.health = 60
        app._handle_mouse_down(1, pygame.Vector2(1095, 625))
        assert app.player.health == 90
        assert app.player.tactical_cooldown == 38
    finally:
        app.close()


def test_windows_virtual_q_fallback_activates_repair(monkeypatch) -> None:
    app = NeonSortieApp(headless=True, save_enabled=False)
    try:
        app.selected_tactical = 2
        app.start_run()
        assert app.player is not None
        app.player.health = 60
        monkeypatch.setattr(
            app,
            "_windows_virtual_key_down",
            lambda virtual_key: virtual_key == 0x51,
        )
        app._poll_skill_keys()
        assert app.player.health == 90
        assert app.player.tactical_cooldown == 38
    finally:
        app.close()


def test_text_input_q_fallback_activates_repair() -> None:
    app = NeonSortieApp(headless=True, save_enabled=False)
    try:
        app.selected_tactical = 2
        app.start_run()
        assert app.player is not None
        app.player.health = 60
        pygame.event.clear()
        pygame.event.post(pygame.event.Event(pygame.TEXTINPUT, text="Q"))

        app.handle_events()

        assert app.player.health == 90
        assert app.player.tactical_cooldown == 38
    finally:
        app.close()


def test_player_drag_has_priority_when_overlapping_skill_icon() -> None:
    app = NeonSortieApp(headless=True, save_enabled=False)
    try:
        app.selected_tactical = 2
        app.start_run()
        assert app.player is not None
        app.player.health = 60
        app.player.pos.update(1095, 625)

        app._handle_mouse_down(1, pygame.Vector2(1095, 625))

        assert app.player.dragging
        assert app.player.health == 60
        assert app.player.tactical_cooldown == 0
    finally:
        app.close()


def test_repair_reports_full_health_and_cooldown_reasons() -> None:
    app = NeonSortieApp(headless=True, save_enabled=False)
    try:
        app.selected_tactical = 2
        app.start_run()
        assert not app.request_tactical_skill()
        assert "耐久已满" in app.toast.text

        assert app.player is not None
        app.player.health = 60
        assert app.request_tactical_skill()
        assert not app.request_tactical_skill()
        assert "冷却中" in app.toast.text
    finally:
        app.close()


def test_invulnerability_blocks_damage() -> None:
    app = NeonSortieApp(headless=True, save_enabled=False)
    try:
        app.selected_tactical = 1
        app.start_run()
        assert app.player is not None
        health = app.player.health
        assert app.request_tactical_skill()
        app.damage_player(50)
        assert app.player.health == health
    finally:
        app.close()
