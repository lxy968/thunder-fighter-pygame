"""Cached original arcade scenery and small visual effects (no external assets)."""
from __future__ import annotations
import math
import pygame


def ring(surface: pygame.Surface, pos: pygame.Vector2, color: tuple[int,int,int], life: float, total: float, radius: float) -> None:
    progress=1-max(0,min(1,life/total))
    r=max(4,int(7+radius*progress))
    fx=pygame.Surface((r*2+6,r*2+6),pygame.SRCALPHA)
    pygame.draw.circle(fx,(*color,int(230*(1-progress))),fx.get_rect().center,r,max(1,int(4*(1-progress))))
    surface.blit(fx,fx.get_rect(center=pos))

def corners(surface: pygame.Surface, rect: pygame.Rect, color: tuple[int,int,int], length: int=13) -> None:
    for x,y,dx,dy in ((rect.left,rect.top,1,1),(rect.right-1,rect.top,-1,1),(rect.left,rect.bottom-1,1,-1),(rect.right-1,rect.bottom-1,-1,-1)):
        pygame.draw.line(surface,color,(x,y),(x+dx*length,y),2)
        pygame.draw.line(surface,color,(x,y),(x,y+dy*length),2)


def laser_column(height: int) -> pygame.Surface:
    """Cache the beam profile. The hot core falls off into a transparent halo."""
    beam = pygame.Surface((161, height), pygame.SRCALPHA)
    for x in range(161):
        d = abs(x - 80)
        glow = math.exp(-((d / 33) ** 2))
        core = math.exp(-((d / 10) ** 2))
        color = (int(38 + 214 * core), int(123 + 130 * glow), 255, int(250 * glow))
        pygame.draw.line(beam, color, (x, 0), (x, height - 1))
    return beam
