"""Concrete game objects. Rendering lives in :mod:`game.app`."""

from __future__ import annotations

from dataclasses import dataclass

import pygame

from . import settings as S
from .core import clamp, limit_speed


class Paddle:
    """The player's paddle: moves sideways, can grow and shrink."""

    def __init__(self) -> None:
        self.rect = pygame.Rect(0, 0, S.PADDLE_WIDTH, S.PADDLE_HEIGHT)
        self.rect.centerx = S.WIDTH // 2
        self.rect.bottom = S.HEIGHT - S.PADDLE_BOTTOM_GAP
        self.speed = S.PADDLE_SPEED
        self.hit_flash = 0.0

    def resize(self, width: float) -> None:
        width = clamp(width, S.PADDLE_MIN_WIDTH, S.PADDLE_MAX_WIDTH)
        centerx = self.rect.centerx
        self.rect.width = int(width)
        self.rect.centerx = int(clamp(centerx,
                                      S.PLAY_LEFT + self.rect.width // 2,
                                      S.PLAY_RIGHT - self.rect.width // 2))

    def move_to(self, x: float) -> None:
        """Centre the paddle on *x*, staying inside the walls."""
        half = self.rect.width // 2
        self.rect.centerx = int(clamp(x, S.PLAY_LEFT + half,
                                      S.PLAY_RIGHT - half))

    def update(self, dt: float, keys) -> None:
        direction = (1 if keys[pygame.K_RIGHT] or keys[pygame.K_d] else 0)
        direction -= (1 if keys[pygame.K_LEFT] or keys[pygame.K_a] else 0)
        self.hit_flash = max(0.0, self.hit_flash - dt * 6.0)
        if direction:
            self.rect.x += int(direction * self.speed * dt)
            half = self.rect.width // 2
            self.rect.centerx = int(clamp(self.rect.centerx,
                                          S.PLAY_LEFT + half,
                                          S.PLAY_RIGHT - half))


class Ball:
    """A ball with a short trail for the neon look."""

    def __init__(self, position, velocity, radius: int = S.BALL_RADIUS) -> None:
        self.pos = pygame.Vector2(position)
        self.vel = pygame.Vector2(velocity)
        self.radius = radius
        self.trail: list[pygame.Vector2] = []
        # Remembered horizontal bias, so a dead-centre paddle hit does not
        # reset the rally into a perfectly vertical bounce.
        self.drift_sign = 1.0

    @property
    def rect(self) -> pygame.Rect:
        size = self.radius * 2
        rect = pygame.Rect(0, 0, size, size)
        rect.center = (round(self.pos.x), round(self.pos.y))
        return rect

    def record_trail(self, limit: int = 8) -> None:
        self.trail.append(pygame.Vector2(self.pos))
        if len(self.trail) > limit:
            del self.trail[0]

    def nudge_speed(self, speed: float) -> None:
        self.vel = limit_speed(self.vel, speed)

    def clone_with_angle(self, angle: float, speed: float) -> "Ball":
        base = self.vel.copy()
        if base.length_squared() == 0:
            base = pygame.Vector2(0.0, -1.0)
        return Ball(self.pos, base.rotate(angle).normalize() * speed,
                    self.radius)


class Brick:
    """One destructible (or steel) block."""

    def __init__(self, rect: pygame.Rect, hp: int, steel: bool = False) -> None:
        self.rect = rect
        self.max_hp = hp
        self.hp = hp
        self.steel = steel
        self.flash = 0.0

    @property
    def color(self) -> tuple[int, int, int]:
        if self.steel:
            return S.STEEL
        return S.BRICK_COLORS.get(self.hp, S.WHITE)

    def damage(self) -> bool:
        """Apply one hit; return True when the brick is destroyed."""
        self.hp -= 1
        self.flash = 0.14
        return self.hp <= 0


class PowerUp:
    """A falling capsule the paddle can catch."""

    def __init__(self, center, kind: str) -> None:
        self.rect = pygame.Rect(0, 0, S.POWERUP_SIZE, S.POWERUP_SIZE)
        self.rect.center = center
        self.kind = kind
        self.speed = S.POWERUP_FALL_SPEED
        self.alpha_phase = 0.0

    @property
    def color(self) -> tuple[int, int, int]:
        return S.POWERUP_COLORS.get(self.kind, S.WHITE)

    @property
    def label(self) -> str:
        return S.POWERUP_LABELS.get(self.kind, "?")

    def update(self, dt: float) -> None:
        self.rect.y += int(self.speed * dt)
        self.alpha_phase = (self.alpha_phase + dt * 6.0) % 6.28318


@dataclass
class Particle:
    """A spark of debris from a broken brick."""

    pos: pygame.Vector2
    vel: pygame.Vector2
    color: tuple[int, int, int]
    life: float
    max_life: float
    size: float = 3.0

    def update(self, dt: float) -> None:
        self.pos += self.vel * dt
        self.vel *= 0.94
        self.life -= dt

    @property
    def alive(self) -> bool:
        return self.life > 0.0

    @property
    def fade(self) -> float:
        return max(0.0, self.life / self.max_life)
