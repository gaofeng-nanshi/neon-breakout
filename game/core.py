"""Pure gameplay maths.

Nothing in here touches a window, a clock or a sound, which keeps the rules
easy to reason about and cheap to unit-test.
"""

from __future__ import annotations

import math
from typing import Mapping

import pygame

POWERUP_WEIGHTS: Mapping[str, int] = {
    "expand": 4,
    "multi": 3,
    "slow": 2,
    "life": 1,
}


def clamp(value: float, low: float, high: float) -> float:
    """Constrain *value* to the inclusive range [low, high]."""
    if value < low:
        return low
    if value > high:
        return high
    return value


def limit_speed(velocity: pygame.Vector2, speed: float) -> pygame.Vector2:
    """Return a copy of *velocity* rescaled to exactly *speed* px/s."""
    if velocity.length_squared() == 0:
        return pygame.Vector2(0.0, -speed)
    return velocity.normalize() * speed


def launch_velocity(angle: float, speed: float) -> pygame.Vector2:
    """Upward velocity for a launch angle measured from straight up."""
    return pygame.Vector2(math.sin(angle) * speed, -math.cos(angle) * speed)


def bounce_off_paddle(
    ball_x: float,
    paddle_rect: pygame.Rect,
    speed: float,
    max_angle: float = math.radians(60.0),
) -> pygame.Vector2:
    """Outgoing velocity after a paddle hit.

    A hit dead centre sends the ball straight up; the further from the centre,
    the flatter the angle (up to *max_angle*), which gives the player steering
    control instead of relying on luck.
    """
    half = max(paddle_rect.width / 2.0, 1.0)
    offset = clamp((ball_x - paddle_rect.centerx) / half, -1.0, 1.0)
    return launch_velocity(offset * max_angle, speed)


def rect_hit_side(
    ball_rect: pygame.Rect, brick_rect: pygame.Rect
) -> str | None:
    """Which axis the ball crossed to enter *brick_rect*: ``"x"``, ``"y"``, None.

    The decision is made from the ball's **centre**: if the centre is outside
    the brick vertically, the contact is a top/bottom hit, and likewise for the
    sides. Deciding this from overlap depth instead makes a ball grazing a
    brick's edge flip axis every frame, which pins it in place.
    """
    if not ball_rect.colliderect(brick_rect):
        return None

    centre_x, centre_y = ball_rect.center
    inside_x = brick_rect.left < centre_x < brick_rect.right
    inside_y = brick_rect.top < centre_y < brick_rect.bottom

    if inside_x and inside_y:
        # Centre buried in the brick (only happens after a resized field):
        # the shallowest penetration wins.
        depth_x = min(centre_x - brick_rect.left, brick_rect.right - centre_x)
        depth_y = min(centre_y - brick_rect.top, brick_rect.bottom - centre_y)
        return "x" if depth_x < depth_y else "y"
    if inside_x:
        return "y"
    if inside_y:
        return "x"

    # A corner touch: use the nearest face.
    distance_x = min(abs(centre_x - brick_rect.left),
                     abs(centre_x - brick_rect.right))
    distance_y = min(abs(centre_y - brick_rect.top),
                     abs(centre_y - brick_rect.bottom))
    return "x" if distance_x < distance_y else "y"


def sub_steps(
    velocity: pygame.Vector2, dt: float, max_move: float
) -> int:
    """Split one frame of movement so a fast ball cannot tunnel through."""
    distance = velocity.length() * dt
    return max(1, math.ceil(distance / max(max_move, 1e-6)))


def pick_powerup(
    roll: float, weights: Mapping[str, int] = POWERUP_WEIGHTS
) -> str:
    """Map a uniform roll in [0, 1) onto a weighted power-up kind."""
    total = float(sum(weights.values()))
    acc = 0.0
    for kind, weight in weights.items():
        acc += weight / total
        if roll < acc:
            return kind
    return next(reversed(weights))


def score_for_brick(max_hp: int) -> int:
    """Tougher bricks are worth more, so clearing them feels rewarded."""
    return 10 * max(1, max_hp)
