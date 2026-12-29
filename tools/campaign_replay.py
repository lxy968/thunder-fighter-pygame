"""Run the full campaign with keyboard inputs. No checkpoints or state overrides."""
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch

import pygame

from neon_sortie.app import NeonSortieApp
from tools.sortie_demo import steer, tap


def fly_wave(game, held):
    p = game.player
    if p.tactical_ready and p.health_normalized <= .62:
        tap(pygame.K_q)
    if len(game.enemies) >= 3 and p.main_ready:
        tap(pygame.K_SPACE)
    drops = [d for d in game.pickups if d.pos.y > 385]
    danger = [e for e in game.enemies if e.pos.y < p.pos.y + 20]
    if drops:
        x = max(drops, key=lambda d: d.pos.y).pos.x
    elif danger:
        x = max(danger, key=lambda e: e.pos.y - .42 * abs(e.pos.x - p.pos.x)).pos.x
    else:
        x = 640
    dx = x - p.pos.x
    if abs(dx) > 12:
        held[pygame.K_d if dx > 0 else pygame.K_a] = True
    held[pygame.K_LSHIFT] = abs(dx) < 30


def replay():
    game = NeonSortieApp(headless=True, save_enabled=False)
    target = Path("qa-output")
    target.mkdir(exist_ok=True)
    held = defaultdict(bool)
    waves, phases = set(), set()
    try:
        for key in (pygame.K_RETURN, pygame.K_LEFT, pygame.K_3, pygame.K_UP, pygame.K_RETURN):
            tap(key)
            game.handle_events()
            game.draw()
        with patch.object(pygame.key, "get_pressed", return_value=held):
            for frame in range(60 * 280):
                held.clear()
                p = game.player
                if game.state == "upgrade":
                    print(f"Fitting module {sum(p.mods)+1} at {game.elapsed:.1f}s, kills={game.destroyed}")
                    game.draw()
                    pygame.image.save(game.screen, target / f"fit-{sum(p.mods)}.png")
                    tap((pygame.K_1, pygame.K_2, pygame.K_3)[sum(p.mods)])
                if game.state == "playing":
                    if game.boss_sequence_started:
                        steer(game, held)
                    else:
                        fly_wave(game, held)
                game.handle_events()
                game.update(1/60)
                if game.current_wave_index >= 0:
                    waves.add(game.current_wave_index)
                if game.boss:
                    phases.add(game.boss.phase)
                if frame in (8100, 9370, 9880, 10300, 11220, 11350, 11430, 11530):
                    game.draw()
                    pygame.image.save(game.screen, target / f"sector-{frame}.png")
                if game.state == "result":
                    print(f"Victory={game.result_victory} flight={game.elapsed:.1f}s kills={game.destroyed} "
                          f"combo={game.best_streak} grazes={p.grazes} score={game.score}")
                    game.draw()
                    pygame.image.save(game.screen, target / "campaign-report.png")
                    assert game.result_victory and waves == set(range(7)) and phases == {0, 1, 2}
                    return
        raise RuntimeError("Campaign timed out")
    finally:
        game.close()


if __name__ == "__main__":
    replay()
