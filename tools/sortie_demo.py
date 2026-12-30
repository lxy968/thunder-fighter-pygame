"""Play the boss drill by keyboard at 60 Hz, optionally capturing the window at 30 fps."""

from collections import defaultdict
from pathlib import Path
from unittest.mock import patch
import argparse
import math
import subprocess

import pygame

from neon_sortie.app import NeonSortieApp
from tools.replay_audio import multiplex


def tap(key):
    for action in (pygame.KEYDOWN, pygame.KEYUP):
        pygame.event.post(pygame.event.Event(action, key=key))


def steer(game, held):
    p, boss = game.player, game.boss
    if p.pos.y > 590:
        held[pygame.K_w] = True
    if boss is None or boss.entering:
        return
    # Predict a gun solution. Change course in small steps like a human pilot.
    lead = 0.37
    if boss.rails or boss.transition_pause:
        lead = 0
    x = 640 + 295 * math.sin(boss.motion + lead * (0.62 + 0.14 * boss.phase))
    if game.elapsed < 4.7 and boss.pods[1]:
        x += 138
    elif 7.5 < game.elapsed < 10 and boss.pods[-1]:
        x -= 138
    dx = x - p.pos.x
    if abs(dx) > 4:
        held[pygame.K_d if dx > 0 else pygame.K_a] = True
    held[pygame.K_LSHIFT] = abs(dx) < 28
    if game.elapsed > 4.2 and p.main_ready:
        tap(pygame.K_SPACE)
    if p.tactical_ready and p.health_normalized < 0.59:
        tap(pygame.K_q)


def replay(video=False, capture=False):
    target = Path("qa-output")
    if video or capture:
        target.mkdir(exist_ok=True)
    game = NeonSortieApp(headless=True, save_enabled=False)
    held = defaultdict(bool)
    phases = set()
    snaps = set()
    writer = None
    try:
        if video:
            events = []

            def record(name, volume=1.0):
                events.append((frame, name, volume * game.sounds.volume))

            game.sounds.play = record
            writer = subprocess.Popen(
                [
                    "ffmpeg",
                    "-loglevel",
                    "error",
                    "-y",
                    "-f",
                    "rawvideo",
                    "-pix_fmt",
                    "rgb24",
                    "-s:v",
                    "1280x720",
                    "-r",
                    "30",
                    "-i",
                    "pipe:0",
                    "-an",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-threads",
                    "4",
                    "-crf",
                    "19",
                    "-pix_fmt",
                    "yuv420p",
                    "-movflags",
                    "+faststart",
                    str(target / "drill-video.mp4"),
                ],
                stdin=subprocess.PIPE,
            )
        keys = {
            102: pygame.K_RETURN,
            168: pygame.K_RIGHT,
            234: pygame.K_RIGHT,
            262: pygame.K_3,
            285: pygame.K_UP,
            322: pygame.K_b,
        }
        finish = 0
        with patch.object(pygame.key, "get_pressed", return_value=held):
            for frame in range(60 * 110):
                held.clear()
                if frame in keys:
                    tap(keys[frame])
                if game.state == "playing":
                    steer(game, held)
                game.handle_events()
                game.update(1 / 60)
                p, b = game.player, game.boss
                tag = {56: "hangar", 140: "aegis", 204: "comet", 304: "loadout"}.get(frame)
                if game.state == "result":
                    if not finish:
                        tag = "victory" if game.result_victory else "defeat"
                        print(
                            f"{tag} {game.elapsed:.2f}s, HP={p.health}, grazes={p.grazes}, score={game.score}"
                        )
                    finish += 1
                elif game.state == "breakup" and game.breakup_age > 0.57:
                    tag = "breakup"
                elif game.state == "playing" and b and not b.entering:
                    if b.phase not in phases:
                        phases.add(b.phase)
                        print(f"phase {b.phase + 1} at {game.elapsed:.1f}, HP={p.health}, pods={b.pods}")
                    if b.rails:
                        rail = b.rails[0]
                        if rail.firing:
                            tag = f"beam{b.phase}"
                        elif rail.age > 0.7:
                            tag = f"warning{b.phase}"
                    if not tag and b.phase_elapsed > 3.05:
                        tag = f"pattern{b.phase}"
                    if not tag and p.surge > 1 and len(game.enemy_bullets) > 46:
                        tag = f"surge{b.phase}"
                snap = capture and tag and tag not in snaps
                if snap or (writer and frame % 2 == 0):
                    game.draw()
                    if snap:
                        pygame.image.save(game.screen, target / (tag + ".png"))
                        snaps.add(tag)
                    if writer and frame % 2 == 0:
                        writer.stdin.write(pygame.image.tobytes(game.screen, "RGB"))
                if finish > (110 if video else 0):
                    assert game.result_victory and phases == {0, 1, 2}
                    return
        raise RuntimeError("Drill timed out")
    finally:
        game.close()
        if writer:
            writer.stdin.close()
            if writer.wait():
                raise RuntimeError("ffmpeg encoding failed")
            if finish:
                multiplex(target, events, frame + 1)


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("--video", action="store_true", help="record gameplay and in-game effects using ffmpeg")
    replay(args.parse_args().video, capture=True)
