"""Presentation for the flight deck, mission, equipment, and debrief."""

from __future__ import annotations

import math
from functools import lru_cache
import pygame

from .assets import resource_path
from .balance import AIRCRAFT, BOSS_TIME, WAVES, TACTICAL_SKILLS
from .entities import WIDTH, HEIGHT

V = pygame.Vector2
Rect = pygame.Rect
ICE = (121, 231, 255)
GOLD = (255, 181, 90)
WHITE = (248, 249, 246)
MUTED = (179, 193, 203)
NAVY = (8, 15, 23)
ORANGE = (255, 88, 35)
CORAL = (255, 102, 77)
LINE = (72, 86, 98)
START = Rect(75, 363, 297, 61)
DRILL = Rect(75, 436, 297, 55)
EXIT = Rect(75, 503, 170, 46)
PRACTICE = Rect(605, 613, 213, 62)
LAUNCH = Rect(870, 613, 352, 62)
BACK = Rect(51, 16, 130, 55)
PLANES = [Rect(58 + i * 169, 569, 153, 106) for i in range(3)]
TACTICS = [Rect(870 + i * 120, 331, 112, 80) for i in range(3)]
TIERS = [Rect(870 + i * 120, 475, 112, 42) for i in range(3)]
PAUSE = Rect(1208, 17, 48, 48)
CONTROLS = (Rect(1050, 595, 93, 92), Rect(1155, 595, 93, 92))
CHOICES = [Rect(109 + i * 360, 211, 342, 307) for i in range(3)]
THRESHOLDS = (10, 40, 85)
GRAZE_LIMIT = 5
MODULES = (
    ("双轨翼炮", "主炮弹道 +1", "基础火力提升 8%", "chevrons-up"),
    ("猎星飞弹", "自动发射两枚追踪弹", "重复装配可提高发射频率", "rocket"),
    ("回流装甲", "立即修复 30 耐久", "每次擦弹额外恢复 2 耐久", "shield-plus"),
)
SYMBOLS = {
    "overdrive": "chevrons-up",
    "laser": "zap",
    "interceptor": "scan-line",
    "invulnerable": "shield",
    "support": "plane",
    "repair": "shield-plus",
}
CODES = ("A E G I S", "C O M E T", "B A S T I O N")


@lru_cache(maxsize=100)
def glyph(name, size, color):
    # Keep Lucide's strokes and paths. Resolve the SVG's currentColor in the UI theme.
    import io

    source = resource_path(f"assets/icons/{name}.svg").read_bytes()
    source = source.replace(b"currentColor", ("#%02x%02x%02x" % color).encode())
    return pygame.image.load_sized_svg(io.BytesIO(source), (size, size))


def icon(dst, name, center, size=20, color=WHITE):
    sprite = glyph(name, size, color)
    dst.blit(sprite, sprite.get_rect(center=center))


def label(game, dst, text, xy, size=16, color=WHITE, bold=False, anchor="midleft"):
    return game.draw_text(dst, text, size, color, xy, anchor=anchor, bold=bold)


def number(game, dst, text, xy, size=26, color=WHITE, anchor="midleft"):
    image = game.assets.display(size).render(str(text), True, color)
    rect = image.get_rect()
    setattr(rect, anchor, xy)
    dst.blit(image, rect)


def wash(dst, rect, color, alpha):
    layer = pygame.Surface(rect.size, pygame.SRCALPHA)
    layer.fill((*color, alpha))
    dst.blit(layer, rect)


@lru_cache(maxsize=12)
def fade(w, h, start, end, strength=255, horizontal=False):
    n = w if horizontal else h
    strip = pygame.Surface((w, 1) if horizontal else (1, h), pygame.SRCALPHA)
    for i in range(n):
        t = min(1.0, max(0.0, (i / n - start) / (end - start)))
        strip.set_at((i, 0) if horizontal else (0, i), (6, 13, 23, round(strength * t * t * (3 - 2 * t))))
    return pygame.transform.scale(strip, (w, h))


def keycap(game, dst, name, center, light=False):
    rect = Rect(0, 0, max(28, len(name) * 9 + 16), 25)
    rect.center = center
    ink = NAVY if light else WHITE
    pygame.draw.rect(dst, (135, 146, 155) if light else (125, 140, 154), rect, 1, border_radius=4)
    label(game, dst, name, center, 12, ink, True, "center")


def action(game, dst, rect, text, key, primary=False):
    hot = rect.collidepoint(game.logical_mouse())
    if primary:
        pygame.draw.rect(dst, WHITE if not hot else (255, 223, 192), rect)
        badge = Rect(rect.right - rect.h, rect.y, rect.h, rect.h)
        pygame.draw.rect(dst, ORANGE, badge)
        icon(dst, "arrow-right", badge.center, 26)
        keycap(game, dst, key, (badge.x - 44, rect.centery), True)
        label(game, dst, text, (rect.x + 19, rect.centery - 1), 21, NAVY, True)
    else:
        if hot:
            wash(dst, rect, WHITE, 33)
        label(game, dst, text, (rect.x + 19, rect.centery - 1), 19, WHITE, True)
        keycap(game, dst, key, (rect.right - 38, rect.centery))
        pygame.draw.line(dst, WHITE if hot else LINE, rect.bottomleft, rect.bottomright)


def mark(dst, x, y):
    for i in range(3):
        a = x + i * 12
        pygame.draw.polygon(dst, ORANGE, [(a, y + 12), (a + 10, y - 12), (a + 19, y - 12), (a + 9, y + 12)])


def read_scene(n):
    return pygame.image.load(str(resource_path(f"assets/world/earth{n}.jpg"))).convert()


class Hangar:
    def __init__(self, game):
        self.dawn = pygame.transform.smoothscale(read_scene(5), (1330, 750))
        self.dawn.blit(fade(1330, 750, 0.64, 0.02, 242, True), (0, 0))
        self.dawn.blit(fade(1330, 750, 0.53, 1, 230), (0, 0))
        self.dawn.blit(fade(1330, 165, 1, 0, 145), (0, 0))
        self.bay = pygame.transform.smoothscale(read_scene(7), (1280, 854))
        self.bay.fill((90, 108, 129), special_flags=pygame.BLEND_RGB_MULT)
        self.bay.blit(fade(WIDTH, HEIGHT, 0.41, 0.70, 248, True), (0, 0))
        self.bay.blit(fade(WIDTH, HEIGHT, 0.43, 0.97, 223), (0, 0))
        self.bay.blit(fade(WIDTH, 280, 1, 0, 193), (0, 0))
        self.terrain = []
        for i in (4, 7, 6):
            ground = pygame.transform.smoothscale(read_scene(i), (1554, 1036))
            ground.fill((53, 78, 99), special_flags=pygame.BLEND_RGB_MULT)
            ground.fill((4, 10, 18), special_flags=pygame.BLEND_RGB_ADD)
            self.terrain.append(ground)

    def sky(self, game, dst):
        t = game.elapsed
        i = 2 if game.practice else min(2, int(t // 74))
        xy = (round(-135 - 120 * math.sin(t * 0.038)), round(-158 - 152 * math.cos(t * 0.09)))
        dst.blit(self.terrain[i], xy)
        if i and not game.practice and t < i * 74 + 3:
            prev = self.terrain[i - 1]
            prev.set_alpha(round(255 * (1 - (t - i * 74) / 3)))
            dst.blit(prev, xy)
            prev.set_alpha(None)

    def draw(self, game, dst):
        t = game.seconds
        dst.blit(self.dawn, (int(-25 + 13 * math.sin(t * 0.14)), -14))
        airframe = AIRCRAFT[game.selected_aircraft]
        cover = "hero.png" if game.selected_aircraft == 0 else airframe.sprite[:2].lower() + "-bay.png"
        fighter = game.assets.sprite(cover, (829, 537))
        dst.blit(
            fighter,
            fighter.get_rect(center=(845 + int(math.cos(t * 0.43) * 6), 335 + int(math.sin(t * 0.81) * 5))),
        )
        mark(dst, 75, 52)
        label(game, dst, "黑曜星环", (131, 52), 18, WHITE, True)
        icon(dst, "trophy", (1056, 51), 19, WHITE)
        label(game, dst, "最高分", (1076, 51), 15)
        number(game, dst, f"{game.high_score:,}", (1205, 50), 27, WHITE, "midright")
        number(game, dst, "THUNDER  FIGHTER", (78, 185), 36, WHITE)
        label(game, dst, "雷霆战机", (68, 260), 100, WHITE, True)
        action(game, dst, START, "选择战机", "ENTER", True)
        action(game, dst, DRILL, "首领演习", "B")
        icon(dst, "power", (104, 526), 17, MUTED)
        label(game, dst, "退出", (125, 526), 16, WHITE if EXIT.collidepoint(game.logical_mouse()) else MUTED)
        label(game, dst, "ESC", (176, 526), 13, MUTED)
        for x, k, txt in [
            (105, "WASD", "移动"),
            (287, "SHIFT", "精准闪避"),
            (493, "空格", "主技能"),
            (644, "Q", "战术技能"),
        ]:
            keycap(game, dst, k, (x, 660))
            label(game, dst, txt, (x + (46 if len(k) > 2 else 32), 659), 15)
        icon(dst, "zap", (1013, 660), 18, GOLD)
        label(game, dst, "擦弹 5 次触发雷暴齐射", (1034, 660), 16)

    def selection(self, game, dst):
        i = game.selected_aircraft
        spec = AIRCRAFT[i]
        tac = TACTICAL_SKILLS[game.selected_tactical]
        level = tac.tiers[game.selected_intensity]
        cursor = game.logical_mouse()
        dst.blit(self.bay, (0, 0))
        icon(dst, "arrow-left", (70, 44), 22, ORANGE if BACK.collidepoint(cursor) else WHITE)
        label(game, dst, "返回", (93, 44), 16)
        keycap(game, dst, "ESC", (161, 45))
        number(game, dst, f"0{i + 1}   /   03", (60, 112), 24, GOLD)
        label(game, dst, CODES[i], (165, 112), 17, WHITE, True)
        label(game, dst, spec.name, (54, 169), 60, WHITE, True)
        label(game, dst, spec.description.split(" · ")[0], (61, 225), 18)
        model = game.assets.sprite(spec.sprite[:2].lower() + "-bay.png", (654, 424))
        dst.blit(model, model.get_rect(center=(459, 302 + round(math.sin(game.seconds * 1.3) * 4))))
        label(game, dst, "←  →    切换战机", (60, 542), 15, MUTED)
        for j, rect in enumerate(PLANES):
            hot = j == i
            wash(dst, rect, (232, 241, 255), 49 if hot else (37 if rect.collidepoint(cursor) else 13))
            thumb = game.assets.sprite(AIRCRAFT[j].sprite, (77, 77))
            dst.blit(thumb, thumb.get_rect(center=(rect.centerx, rect.y + 40)))
            label(
                game,
                dst,
                AIRCRAFT[j].name,
                (rect.centerx, rect.y + 87),
                15,
                WHITE if hot else MUTED,
                hot,
                "center",
            )
            if hot:
                pygame.draw.rect(dst, ORANGE, (rect.x, rect.bottom - 4, rect.w, 4))
        label(game, dst, "出击配置", (870, 60), 28, WHITE, True)
        for j, (name, val, ratio) in enumerate(
            (
                ("耐久", str(spec.max_health), spec.max_health / 145),
                ("速度", f"{spec.move_speed / 50:.1f}", spec.move_speed / 440),
                ("火力", f"×{spec.damage_multiplier:.2f}", spec.damage_multiplier / 1.22),
            )
        ):
            y = 116 + j * 32
            label(game, dst, name, (870, y), 16, MUTED)
            pygame.draw.rect(dst, (54, 65, 77), (928, y - 2, 214, 5))
            pygame.draw.rect(dst, WHITE, (928, y - 2, round(214 * ratio), 5))
            number(game, dst, val, (1222, y), 21, WHITE, "midright")
        icon(dst, SYMBOLS[spec.skill_type], (884, 237), 25, GOLD)
        label(game, dst, spec.skill_name, (909, 235), 20, WHITE, True)
        label(game, dst, f"冷却 {spec.skill_cooldown} 秒", (1222, 236), 14, MUTED, False, "midright")
        label(
            game,
            dst,
            (
                "清除身边敌弹，打开突围缺口。",
                "蓄能后纵向贯穿，对首领有伤害上限。",
                "短时间内提升主炮射速和伤害。",
            )[i],
            (871, 268),
            15,
            MUTED,
        )
        label(game, dst, "战术技能", (870, 309), 16, WHITE, True)
        label(game, dst, "按 1 / 2 / 3 切换", (1222, 309), 14, MUTED, False, "midright")
        for row, options, entries, chosen in (
            (TACTICS, TACTICAL_SKILLS, True, game.selected_tactical),
            (TIERS, tac.tiers, False, game.selected_intensity),
        ):
            for j, box in enumerate(row):
                on = j == chosen
                ink = NAVY if on else WHITE
                pygame.draw.rect(
                    dst, WHITE if on else ((56, 73, 85) if box.collidepoint(cursor) else (29, 42, 55)), box
                )
                if entries:
                    icon(dst, SYMBOLS[options[j].skill_type], (box.centerx, box.y + 25), 24, ink)
                label(game, dst, options[j].name, (box.centerx, box.bottom - 22), 15, ink, on, "center")
        label(game, dst, "技能强度", (870, 449), 16, WHITE, True)
        label(game, dst, "↑  ↓  调整", (1222, 449), 14, MUTED, False, "midright")
        effect = (
            f"召唤两架僚机支援 {level.strength:g} 秒",
            f"免疫伤害 {level.strength:g} 秒",
            f"修复最大耐久的 {level.strength:.0%}",
        )[game.selected_tactical]
        label(game, dst, effect, (871, 548), 15, GOLD)
        label(game, dst, f"冷却 {level.cooldown:g} 秒", (1222, 548), 15, MUTED, False, "midright")
        action(game, dst, PRACTICE, "首领演习", "B")
        action(game, dst, LAUNCH, "正式出战", "ENTER", True)


def draw_upgrade(game, dst):
    wash(dst, dst.get_rect(), NAVY, 214)
    level = sum(game.player.mods)
    number(game, dst, f"0{level + 1}   /   03", (640, 101), 28, GOLD, "center")
    label(game, dst, "战场改装", (640, 153), 38, WHITE, True, "center")
    for i, (box, item) in enumerate(zip(CHOICES, MODULES)):
        name, effect, desc, symbol = item
        hot = box.collidepoint(game.logical_mouse())
        ink = NAVY if hot else WHITE
        pygame.draw.rect(dst, WHITE if hot else (21, 33, 46), box)
        if hot:
            pygame.draw.rect(dst, ORANGE, (box.x, box.bottom - 5, box.w, 5))
        keycap(game, dst, str(i + 1), (box.x + 35, box.y + 34), hot)
        rank = game.player.mods[i] + 1
        number(game, dst, f"LV.  0{rank}", (box.right - 25, box.y + 33), 20, ink, "midright")
        icon(dst, symbol, (box.centerx, box.y + 103), 60, ORANGE if hot else GOLD)
        label(game, dst, name, (box.centerx, box.y + 169), 26, ink, True, "center")
        label(game, dst, effect, (box.centerx, box.y + 219), 18, ink, False, "center")
        label(game, dst, desc, (box.centerx, box.y + 253), 15, LINE if hot else MUTED, False, "center")
    label(
        game,
        dst,
        "已暂停战斗     /     按 1、2、3 或点击装配，本局可以重复强化",
        (640, 588),
        16,
        WHITE,
        False,
        "center",
    )


def draw_status(game, dst):
    p, boss = game.player, game.boss
    dst.blit(fade(WIDTH, 137, 1, 0.1, 219), (0, 0))
    label(game, dst, p.spec.name, (32, 29), 20, WHITE, True)
    number(game, dst, f"{math.ceil(p.health)} / {int(p.spec.max_health)}", (263, 29), 22, WHITE, "midright")
    bar = ICE if p.health_normalized > 0.55 else (GOLD if p.health_normalized > 0.28 else CORAL)
    pygame.draw.rect(dst, (56, 72, 85), (32, 48, 231, 5))
    pygame.draw.rect(dst, bar, (32, 48, round(231 * p.health_normalized), 5))
    for i in range(1, 8):
        pygame.draw.rect(dst, NAVY, (32 + round(231 * i / 8), 47, 2, 7))
    stats = (("wind", p.speed_level), ("chevrons-up", p.projectile_count), ("flame", p.damage_level))
    for j, (symbol, value) in enumerate(stats):
        x = 41 + j * 84
        icon(dst, symbol, (x, 72), 16, MUTED)
        number(game, dst, value, (x + 15, 72), 19, MUTED)
    if boss:
        label(game, dst, f"黑曜核心   /   {boss.TITLES[boss.phase]}", (394, 28), 18, WHITE, True)
        number(game, dst, f"{math.ceil(boss.normalized_health * 100)}%", (886, 28), 23, WHITE, "midright")
        pygame.draw.rect(dst, (71, 64, 73), (394, 48, 492, 6))
        pygame.draw.rect(dst, CORAL, (394, 48, round(492 * boss.normalized_health), 6))
        for q in (0.33, 0.66):
            pygame.draw.rect(dst, NAVY, (394 + round(q * 492), 47, 4, 8))
        for side, name in [(-1, "左炮"), (1, "右炮")]:
            v = boss.pods[side] / boss.POD_HP
            info = f"{name}  {math.ceil(v * 100)}%" if v else name + "已摧毁"
            label(
                game,
                dst,
                info,
                (394 if side < 0 else 886, 73),
                14,
                GOLD if v else MUTED,
                False,
                "midleft" if side < 0 else "midright",
            )
        if boss.rails:
            r = boss.rails[0]
            text = "轨道炮发射" if r.firing else f"射线锁定   {math.ceil((r.CHARGE - r.age) * 10) / 10:.1f} s"
            label(game, dst, text, (640, 73), 15, CORAL, True, "center")
    elif game.boss_sequence_started:
        label(game, dst, "黑曜核心接近", (640, 40), 20, GOLD, True, "center")
    else:
        remaining = math.ceil(max(0.0, BOSS_TIME - game.elapsed))
        wave = max(1, game.current_wave_index + 1)
        label(game, dst, f"第 {wave} 波   /   黑曜星环", (394, 28), 18, WHITE, True)
        label(game, dst, "首领到达", (754, 30), 14, MUTED)
        number(game, dst, f"{remaining // 60:02d}:{remaining % 60:02d}", (886, 28), 25, WHITE, "midright")
        pygame.draw.rect(dst, (52, 70, 84), (394, 48, 492, 5))
        pygame.draw.rect(dst, WHITE, (394, 48, round(492 * game.elapsed / BOSS_TIME), 5))
        for w in WAVES[1:]:
            pygame.draw.rect(dst, NAVY, (394 + round(w.start / BOSS_TIME * 492), 47, 3, 7))
        tier = sum(p.mods)
        hint = f"再击落 {THRESHOLDS[tier] - game.destroyed} 架可改装" if tier < len(THRESHOLDS) else "改装完成"
        if game.state != "upgrade":
            label(game, dst, hint, (640, 74), 14, MUTED, False, "center")
    label(game, dst, "演习得分" if game.practice else "得分", (978, 32), 14, MUTED)
    number(game, dst, f"{game.score:,}", (1180, 30), 34, WHITE, "midright")
    label(game, dst, f"雷暴 {p.surge:.1f}s" if p.surge else f"擦弹  {p.grazes}", (978, 68), 15, GOLD)
    for i in range(GRAZE_LIMIT):
        on = i < (p.surge / 4 * GRAZE_LIMIT if p.surge else p.charge)
        pygame.draw.rect(dst, GOLD if on else (76, 86, 99), (1060 + 25 * i, 65, 21, 6))
    icon(dst, "pause", PAUSE.center, 24, GOLD if PAUSE.collidepoint(game.logical_mouse()) else WHITE)
    if game.streak >= 2:
        number(game, dst, f"{game.streak}x", (32, 117), 35, GOLD)
        pygame.draw.rect(dst, GOLD, (32, 139, int(90 * game.streak_time / 2.4), 3))
    if p.shield_remaining:
        label(game, dst, f"护盾  {p.shield_remaining:.1f}s", (32, 163), 16, ICE)


def draw_skills(game, dst):
    p = game.player
    tac = TACTICAL_SKILLS[game.selected_tactical]
    abilities = [
        (
            tac.skill_type,
            "Q",
            p.tactical_active,
            p.tactical_cooldown,
            tac.tiers[game.selected_intensity].cooldown,
        ),
        (p.spec.skill_type, "空格", p.main_active, p.main_cooldown, p.spec.skill_cooldown),
    ]
    for rect, (kind, k, active, cd, total) in zip(CONTROLS, abilities):
        disabled = kind == "repair" and p.health_normalized >= 0.99999 and cd <= 0
        tint = GOLD if active > 0 else (MUTED if cd > 0 or disabled else ICE)
        wash(dst, rect, NAVY, 241 if rect.collidepoint(game.logical_mouse()) else 186)
        icon(dst, SYMBOLS[kind], (rect.centerx, rect.y + 28), 31, tint)
        clock = active if active > 0 else cd
        val = (
            "满"
            if disabled
            else (f"{clock:.1f}" if 0 < clock < 10 else str(math.ceil(clock)) if clock else "就绪")
        )
        label(game, dst, k, (rect.x + 10, rect.y + 65), 14, MUTED, True)
        label(game, dst, val, (rect.right - 9, rect.y + 65), 15, WHITE, True, "midright")
        pygame.draw.rect(
            dst, tint, (rect.x, rect.bottom - 3, int(rect.w * (1 - cd / total if not active else 1)), 3)
        )


def pickup_icon(dst, item):
    kind = {
        "speed": "wind",
        "projectile": "chevrons-up",
        "damage": "flame",
        "shield": "shield",
        "repair": "plus",
    }[item.kind]
    rect = Rect(0, 0, 37, 37)
    rect.center = item.pos
    pygame.draw.rect(dst, NAVY, rect, border_radius=8)
    pygame.draw.rect(dst, item.color, rect, 2, border_radius=8)
    icon(dst, kind, rect.center, 22, WHITE)


def pause(game, dst):
    wash(dst, dst.get_rect(), NAVY, 218)
    number(game, dst, "P A U S E", (640, 170), 26, GOLD, "center")
    label(game, dst, "飞行暂停", (640, 225), 43, WHITE, True, "center")
    label(game, dst, "Shift 精准闪避     空格 主技能     Q 战术技能", (640, 283), 16, MUTED, False, "center")
    action(game, dst, Rect(480, 330, 320, 64), "继续战斗", "ESC", True)
    for y, name, symbol in [(414, "重新开始", "rotate-ccw"), (498, "返回主菜单", "arrow-left")]:
        rect = Rect(480, y, 320, 64)
        if rect.collidepoint(game.logical_mouse()):
            wash(dst, rect, WHITE, 35)
        label(game, dst, name, (500, y + 32), 19, WHITE, True)
        icon(dst, symbol, (770, y + 32), 21)
        pygame.draw.line(dst, LINE, rect.bottomleft, rect.bottomright)
    label(game, dst, "音量", (480, 586), 15, MUTED)
    number(game, dst, f"{round(100 * game.sounds.volume)}%", (800, 586), 19, WHITE, "midright")
    pygame.draw.rect(dst, LINE, (480, 614, 320, 5))
    pygame.draw.rect(dst, WHITE, (480, 614, round(320 * game.sounds.volume), 5))
    pygame.draw.circle(dst, ORANGE, (480 + round(320 * game.sounds.volume), 616), 7)


RETRY = Rect(75, 535, 302, 61)
LEAVE = Rect(75, 606, 302, 51)


def debrief(game, dst):
    p = game.player
    dst.blit(game.hangar.dawn, (-28, -17))
    wash(dst, dst.get_rect(), NAVY, 90)
    ship = game.assets.sprite(p.spec.sprite[:2].lower() + "-bay.png", (680, 441))
    dst.blit(ship, ship.get_rect(center=(911, 315)))
    mark(dst, 75, 54)
    label(
        game,
        dst,
        "首领演习    /    飞行战报" if game.practice else "黑曜星环    /    飞行战报",
        (130, 54),
        18,
        WHITE,
        True,
    )
    label(game, dst, "任务完成" if game.result_victory else "战机损毁", (68, 165), 68, WHITE, True)
    number(game, dst, f"{game.score:,}", (74, 276), 97, GOLD)
    note = (
        "演习不计入最高分"
        if game.practice
        else ("刷新最高分" if game.new_record else f"最高分  {game.high_score:,}")
    )
    label(game, dst, note, (78, 344), 17, WHITE)
    t = int(game.elapsed)
    stats = [
        ("飞行时间", f"{t // 60:02d}:{t % 60:02d}"),
        ("击落", game.destroyed),
        ("最高连击", game.best_streak),
        ("擦弹", p.grazes),
    ]
    for j, (name, val) in enumerate(stats):
        x = 76 + j * 127
        pygame.draw.line(dst, LINE, (x, 399), (x + 108, 399))
        label(game, dst, name, (x, 426), 16, MUTED)
        number(game, dst, val, (x, 465), 36)
    action(game, dst, RETRY, "再次出战", "ENTER", True)
    action(game, dst, LEAVE, "返回主菜单", "ESC")
    tac = TACTICAL_SKILLS[game.selected_tactical]
    label(
        game,
        dst,
        f"{p.spec.name}    /    {p.spec.skill_name}    /    {tac.name} · {tac.tiers[game.selected_intensity].name}",
        (1205, 623),
        18,
        WHITE,
        True,
        "midright",
    )


@lru_cache(maxsize=40)
def flare(radius, color):
    result = pygame.Surface((2 * radius, 2 * radius))
    for r in range(radius, 0, -1):
        a = (1 - r / radius) ** 2
        pygame.draw.circle(result, tuple(int(a * c) for c in color), (radius, radius), r)
    return result


def glow(surface, pos, radius, color):
    img = flare(radius, color)
    surface.blit(img, img.get_rect(center=pos), special_flags=pygame.BLEND_RGB_ADD)


def draw_rails(world, boss):
    for r in boss.rails:
        axis = r.end - r.origin
        offset = axis.normalize().rotate(90) * r.HALF_WIDTH
        if r.firing:
            for width, color in (
                (53, (255, 65, 40, 63)),
                (30, (255, 70, 44)),
                (17, (255, 178, 71)),
                (8, WHITE),
            ):
                edge = offset * (width / (2 * r.HALF_WIDTH))
                pygame.draw.polygon(
                    world, color, (r.origin - edge, r.end - edge, r.end + edge, r.origin + edge)
                )
        else:
            strength = r.age / r.CHARGE
            pygame.draw.polygon(
                world,
                (255, 65, 57, 34 + int(58 * strength)),
                (r.origin - offset, r.end - offset, r.end + offset, r.origin + offset),
            )
            for sign in (-1, 1):
                pygame.draw.line(world, (255, 120, 76, 190), r.origin + sign * offset, r.end + sign * offset, 2)
            for n in range(14):
                at = r.origin + axis * ((n / 14 + strength * 0.54) % 1)
                pygame.draw.lines(
                    world, GOLD, False, [at - offset * 0.5, at + axis.normalize() * 8, at + offset * 0.5], 2
                )


def draw_carrier(game, world, boss):
    def part(name, size, pos):
        sprite = game.assets.sprite(name + ".png", size)
        world.blit(sprite, sprite.get_rect(center=pos))

    c = boss.pos
    # Pair the bomber's wing with engine nacelles, then cover both roots with the hull.
    part("elite", (458, 193), c + (0, -1))
    for side in (-1, 1):
        part("cruiser", (156, 113), c + (side * 134, -4))
        part("weaver", (123, 103), c + (side * 83, -15))
    part("cruiser", (305, 204), c + (0, 1))
    for sign, hp in boss.pods.items():
        pos = boss.pod_position(sign)
        if hp:
            part("emitter", (89, 89), pos)
            glow(world, pos, 30, (242, 66, 23))
            pygame.draw.circle(world, WHITE, pos, 6)
            pygame.draw.arc(
                world,
                GOLD if not boss.rails else CORAL,
                Rect(pos.x - 34, pos.y - 34, 68, 68),
                math.pi / 2,
                math.pi / 2 + math.tau * hp / boss.POD_HP,
                2,
            )
        else:
            pygame.draw.circle(world, (28, 26, 35, 185), pos, 19)
            for angle in (0, 2, 4):
                pygame.draw.arc(
                    world, (217, 91, 44), Rect(pos.x - 16, pos.y - 16, 32, 32), angle, angle + 1.12, 2
                )
    reactor = c + (0, 15)
    glow(world, reactor, 51, (255, 80, 20))
    pygame.draw.circle(world, (255, 193, 128), reactor, 11)
    pygame.draw.circle(world, WHITE, reactor, 6)
    for i in range(3):
        a = game.elapsed * 1.7 + i * math.tau / 3
        pygame.draw.arc(
            world, WHITE if boss.flash else CORAL, Rect(reactor.x - 23, reactor.y - 23, 46, 46), a, a + 1.62, 2
        )


def draw_breakup(surface, boss, age):
    """Layer a short hot core and a spreading shockwave over the last frame."""
    if age < 0.48:
        return
    t = (age - 0.48) / 1.15
    fade = max(0.0, 1 - t)
    x, y = boss.pos
    radius = int(44 + 420 * (1 - fade**3))
    flash = pygame.Surface((WIDTH, HEIGHT))
    for i in range(32, 0, -1):
        tone = fade**2 * (1 - i / 33) ** 3
        pygame.draw.circle(
            flash, (int(255 * tone), int(173 * tone), int(94 * tone)), (x, y), int(radius * i / 32)
        )
    for h in range(18, 0, -1):
        tone = fade**2 * (1 - h / 19)
        pygame.draw.ellipse(
            flash,
            (int(255 * tone), int(213 * tone), int(178 * tone)),
            (x - radius * 2, y - h, radius * 4, 2 * h),
        )
    surface.blit(flash, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
