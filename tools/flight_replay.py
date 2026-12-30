"""Reproduce a whole run from keyboard input. Run 'python -m tools.flight_replay'."""
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch

import pygame

from neon_sortie.app import NeonSortieApp


def replay() -> None:
    target = Path("qa-output")
    target.mkdir(exist_ok=True)
    game = NeonSortieApp(headless=True, save_enabled=False)

    def press(key: int) -> None:
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=key))
        pygame.event.post(pygame.event.Event(pygame.KEYUP, key=key))

    try:
        for key in (pygame.K_RETURN, pygame.K_RIGHT, pygame.K_RETURN):
            press(key)
            game.handle_events()
            game.draw()
        assert game.state == "playing" and game.player is not None
        held = defaultdict(bool)
        with patch.object(pygame.key, "get_pressed", return_value=held):
            for frame in range(60 * 240):
                held.clear()
                if game.state == "upgrade":
                    game.draw()
                    pygame.image.save(game.screen, target / f"upgrade-{sum(game.player.mods)}.png")
                    press((pygame.K_2, pygame.K_1, pygame.K_3)[sum(game.player.mods)])
                if game.enemies:
                    dx = max(game.enemies, key=lambda enemy: enemy.pos.y).pos.x - game.player.pos.x
                    if abs(dx) > 12:
                        held[pygame.K_d if dx > 0 else pygame.K_a] = True
                if len(game.enemies) >= 3 and game.player.main_ready:
                    press(pygame.K_SPACE)
                if len(game.enemies) >= 2 and game.player.tactical_ready:
                    press(pygame.K_q)
                game.handle_events()
                game.update(1 / 60)
                if frame in (2430, 2460, 2520, 2820):
                    game.draw()
                    pygame.image.save(game.screen, target / f"flight-{frame}-{len(game.enemies)}-{game.streak}.png")
                if game.state == "result":
                    game.draw()
                    pygame.image.save(game.screen, target / "report.png")
                    print(f"Flight {game.elapsed:.1f}s, kills={game.destroyed}, combo={game.best_streak}, score={game.score}")
                    return
        raise RuntimeError("No report after 240 seconds")
    finally:
        game.close()


if __name__ == "__main__":
    replay()
