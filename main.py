from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pygame

from neon_sortie import __version__
from neon_sortie.app import NeonSortieApp


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="《雷霆战机》Python/Pygame 独立版")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--smoke-test", action="store_true", help="运行无窗口冒烟测试")
    parser.add_argument("--visual-qa", action="store_true", help="自动生成界面验收截图")
    parser.add_argument("--qa-dir", default="qa-output", help="视觉验收截图输出目录")
    parser.add_argument("--max-frames", type=int, default=None, help="到达帧数后自动退出")
    return parser.parse_args()


def run_smoke_test() -> int:
    app = NeonSortieApp(headless=True, save_enabled=False)
    try:
        app.state = "selection"
        app.selected_aircraft = 1
        app.selected_tactical = 0
        app.selected_intensity = 1
        app.start_run()
        if app.player is None or app.state != "playing":
            raise RuntimeError("游戏流程未能进入战斗状态")
        if not app.activate_main_skill():
            raise RuntimeError("主技能未能激活")
        if not app.activate_tactical_skill() or len(app.wingmen) != 2:
            raise RuntimeError("友军支援未能生成两架僚机")
        support_verified = len(app.wingmen) == 2
        app.run(max_frames=120, fixed_dt=1 / 60)
        if app.player is None or app.player.main_cooldown <= 0:
            raise RuntimeError("技能冷却没有推进")
        if not app.player_bullets:
            raise RuntimeError("自动射击未生成玩家子弹")

        app.selected_tactical = 2
        app.start_run()
        app.player.health = 60
        expected_repair_health = min(app.player.spec.max_health, 90)
        pygame.event.clear()
        pygame.event.post(
            pygame.event.Event(
                pygame.KEYDOWN,
                key=pygame.K_q,
                unicode="Q",
                scancode=pygame.KSCAN_Q,
                mod=pygame.KMOD_SHIFT,
            )
        )
        app.handle_events()
        if app.player.health != expected_repair_health or app.player.tactical_cooldown != 38:
            raise RuntimeError("Q/物理扫描码未能激活战地修复")
        print(
            "[SmokeTest] PASS "
            f"state={app.state} support={support_verified} "
            f"repair_health={app.player.health:.0f} cooldown={app.player.tactical_cooldown:.0f}"
        )
        return 0
    finally:
        app.close()


def run_visual_qa(output_dir: str) -> int:
    target = Path(output_dir).resolve()
    target.mkdir(parents=True, exist_ok=True)
    app = NeonSortieApp(save_enabled=False)

    def capture(game: NeonSortieApp, frame: int) -> None:
        if frame == 3:
            pygame.image.save(game.canvas, target / "00-menu.png")
            for key in (pygame.K_RETURN, pygame.K_RIGHT):
                pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=key))
        elif frame == 8:
            pygame.image.save(game.canvas, target / "01-selection.png")
            pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
        elif frame == 14:
            pygame.image.save(game.canvas, target / "02-skills-ready.png")
            game.activate_main_skill()
            game.activate_tactical_skill()
            game.show_warning("wave", 3.0)
        elif frame == 42:
            pygame.image.save(game.canvas, target / "03-laser-warning.png")
        elif frame == 205:
            pygame.image.save(game.canvas, target / "04-skill-cooldown.png")
            pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
        elif frame == 208:
            assert game.state == "paused"
            pygame.image.save(game.canvas, target / "05-pause.png")
            game.running = False

    try:
        app.run(max_frames=240, fixed_dt=1 / 60, frame_callback=capture)
        required = (
            "00-menu.png",
            "01-selection.png",
            "02-skills-ready.png",
            "03-laser-warning.png",
            "04-skill-cooldown.png",
            "05-pause.png",
        )
        for name in required:
            path = target / name
            if not path.exists() or path.stat().st_size < 10_000:
                raise RuntimeError(f"视觉验收截图无效：{path}")
        print(f"[VisualQA] PASS output={target}")
        return 0
    finally:
        app.close()


def main() -> int:
    args = parse_args()
    if args.smoke_test:
        return run_smoke_test()
    if args.visual_qa:
        return run_visual_qa(args.qa_dir)
    app = NeonSortieApp()
    try:
        return app.run(max_frames=args.max_frames)
    finally:
        app.close()


if __name__ == "__main__":
    sys.exit(main())
