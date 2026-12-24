"""Game state, main loop and the neon renderer.

Every visual is drawn with primitives (rectangles, circles, lines) layered a
few times with darker copies to fake a glow, so the game needs no image files.
"""

from __future__ import annotations

import json
import math
import random
from pathlib import Path

import pygame

from . import settings as S
from .audio import Audio
from .core import (
    bounce_off_paddle,
    clamp,
    launch_velocity,
    limit_speed,
    pick_powerup,
    rect_hit_side,
    score_for_brick,
    sub_steps,
)
from .entities import Ball, Brick, Particle, Paddle, PowerUp
from .levels import BRICK_CHARS, LEVELS, STEEL_CHAR

READY = "ready"
PLAYING = "playing"
PAUSED = "paused"
LEVEL_CLEAR = "level clear"
GAME_OVER = "game over"
WIN = "win"

HIGHSCORE_PATH = Path.home() / ".neon_breakout" / "highscore.json"


def load_highscore() -> int:
    """Read the stored best score; anything unreadable counts as zero."""
    try:
        data = json.loads(HIGHSCORE_PATH.read_text(encoding="utf-8"))
        return int(data["highscore"])
    except (OSError, ValueError, KeyError, TypeError):
        return 0


def save_highscore(score: int) -> None:
    """Persist *score*, silently ignoring a read-only home directory."""
    try:
        HIGHSCORE_PATH.parent.mkdir(parents=True, exist_ok=True)
        HIGHSCORE_PATH.write_text(json.dumps({"highscore": int(score)}),
                                  encoding="utf-8")
    except OSError:
        pass


def shade(color, factor: float) -> tuple[int, int, int]:
    """Darken (factor < 1) or lighten (factor > 1) a colour, clamped to 0-255."""
    return tuple(int(clamp(channel * factor, 0, 255)) for channel in color)


class Game:
    """Holds every object and owns the loop, states and drawing."""

    def __init__(self) -> None:
        pygame.init()
        pygame.display.set_caption(S.TITLE)
        self.screen = pygame.display.set_mode((S.WIDTH, S.HEIGHT))
        self.canvas = pygame.Surface((S.WIDTH, S.HEIGHT)).convert()
        self.clock = pygame.time.Clock()
        self.audio = Audio()
        self.rng = random.Random()
        self.font_small = pygame.font.Font(None, 24)
        self.font_mid = pygame.font.Font(None, 34)
        self.font_big = pygame.font.Font(None, 62)
        self.backdrop = self._make_backdrop()
        self.running = True
        self.highscore = load_highscore()
        self.reset()

    # ------------------------------------------------------------------
    # setup
    # ------------------------------------------------------------------
    def reset(self) -> None:
        """Start a brand new run from level one."""
        self.score = 0
        self.lives = S.START_LIVES
        self.paddle = Paddle()
        self.balls: list[Ball] = []
        self.bricks: list[Brick] = []
        self.powerups: list[PowerUp] = []
        self.particles: list[Particle] = []
        self.shake = 0.0
        self.state = READY
        self.state_timer = 0.0
        self.idle_time = 0.0
        self.idle_ticks = 0
        self.aim_next_launch = False
        self.banner = ""
        self.ball_speed = S.BALL_SPEED_START
        self.load_level(0)
        self.attach_ball()

    @property
    def level(self):
        return LEVELS[self.level_index]

    def load_level(self, index: int) -> None:
        """Build the bricks of level *index* from its ASCII map."""
        level = LEVELS[index]
        self.level_index = index
        self.bricks = []
        self.powerups.clear()
        self.ball_speed = S.BALL_SPEED_START * level.speed_scale
        for row, pattern in enumerate(level.rows):
            for col, char in enumerate(pattern):
                if char not in BRICK_CHARS and char != STEEL_CHAR:
                    continue
                rect = pygame.Rect(
                    S.PLAY_LEFT + S.BRICK_OFFSET_X
                    + col * (S.BRICK_WIDTH + S.BRICK_GAP),
                    S.PLAY_TOP + row * (S.BRICK_HEIGHT + S.BRICK_GAP),
                    S.BRICK_WIDTH,
                    S.BRICK_HEIGHT,
                )
                if char == STEEL_CHAR:
                    self.bricks.append(Brick(rect, hp=1, steel=True))
                else:
                    self.bricks.append(Brick(rect, hp=int(char)))

    def attach_ball(self) -> None:
        """Park a fresh ball on top of the paddle, waiting for a launch."""
        spot = (self.paddle.rect.centerx,
                self.paddle.rect.top - S.BALL_RADIUS - 2)
        self.balls = [Ball(spot, (0, 0))]
        self.stuck = True

    # ------------------------------------------------------------------
    # input
    # ------------------------------------------------------------------
    def handle_events(self, events=None) -> None:
        for event in (events if events is not None else pygame.event.get()):
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == pygame.KEYDOWN:
                self._on_key(event.key)
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self.on_action()
            elif event.type == pygame.MOUSEMOTION:
                if self.state in (READY, PLAYING):
                    self.paddle.move_to(event.pos[0])

    def _on_key(self, key: int) -> None:
        if key == pygame.K_ESCAPE:
            self.running = False
        elif key in (pygame.K_SPACE, pygame.K_RETURN):
            self.on_action()
        elif key == pygame.K_p:
            self.toggle_pause()
        elif key == pygame.K_m:
            self.audio.toggle()
        elif key == pygame.K_r:
            self.reset()

    def on_action(self) -> None:
        """Space / click: launch, continue, or start over."""
        if self.state == READY:
            self.state = PLAYING
            self.launch_ball()
        elif self.state == PLAYING and self.stuck:
            self.launch_ball()
        elif self.state in (GAME_OVER, WIN):
            self.reset()
        elif self.state == LEVEL_CLEAR:
            self.advance_level()

    def toggle_pause(self) -> None:
        if self.state == PLAYING:
            self.state = PAUSED
        elif self.state == PAUSED:
            self.state = PLAYING

    def launch_ball(self) -> None:
        ball = self.balls[0]
        angle = self.rng.uniform(0.40, 0.95) * self.rng.choice((-1, 1))
        if self.aim_next_launch:
            # A recalled ball is sent towards the surviving bricks so a
            # stalemate cannot simply restart all over again.
            self.aim_next_launch = False
            target = self.nearest_brick_center(ball.pos)
            if target is not None:
                direction = target - ball.pos
                if direction.length_squared() > 1.0 and direction.y < 0:
                    angle = clamp(math.atan2(direction.x, -direction.y),
                                  -0.9, 0.9)
        ball.vel = launch_velocity(angle, self.ball_speed)
        self.stuck = False

    # ------------------------------------------------------------------
    # simulation
    # ------------------------------------------------------------------
    def update(self, dt: float) -> None:
        self.shake = max(0.0, self.shake - dt * 46.0)
        for particle in self.particles:
            particle.update(dt)
        self.particles = [p for p in self.particles if p.alive]
        for brick in self.bricks:
            brick.flash = max(0.0, brick.flash - dt)

        if self.state in (READY, PLAYING):
            self.paddle.update(dt, pygame.key.get_pressed())
            if self.stuck and self.balls:
                ball = self.balls[0]
                ball.pos.update(self.paddle.rect.centerx,
                                self.paddle.rect.top - ball.radius - 2)

        if self.state == PLAYING:
            if not self.stuck:
                # Progress means the score moved: a ball can hammer a steel
                # block forever without ever scoring, and that must count as
                # idle time too.
                score_before = self.score
                self.move_balls(dt)
                self.track_idle(dt, self.score != score_before)
            self.update_powerups(dt)
            if not self.balls:
                self.lose_life()
            elif self.level_complete():
                self.clear_level()
        else:
            self.state_timer += dt
            if self.state == LEVEL_CLEAR and self.state_timer > 1.8:
                self.advance_level()

    def track_idle(self, dt: float, scored: bool) -> None:
        """Break a stalemate when the ball shuttles without scoring.

        A ball can end up in a narrow channel between two rows or beside a
        column of bricks and loop for a long time. After three seconds of
        nothing the ball is eased towards the nearest brick; if that still does
        not help, six seconds in it is recalled to the paddle. A rally can
        therefore never drag on forever.
        """
        if scored:
            self.idle_time = 0.0
            self.idle_ticks = 0
            return
        self.idle_time += dt
        if self.idle_time < 3.0:
            return
        self.idle_time = 0.0
        self.idle_ticks += 1
        if self.idle_ticks >= 2:
            self.idle_ticks = 0
            self.recall_balls()
        else:
            for ball in self.balls:
                self.ease_towards_bricks(ball)

    def recall_balls(self) -> None:
        """Put the ball back on the paddle after a stalemate, free of charge."""
        if not self.balls:
            return
        self.attach_ball()
        self.aim_next_launch = True

    def ease_towards_bricks(self, ball: Ball, max_turn: float = 20.0) -> None:
        """Rotate *ball* a little towards the closest destructible brick."""
        target = self.nearest_brick_center(ball.pos)
        if target is None or ball.vel.length_squared() == 0:
            return
        offset = ball.vel.normalize().angle_to((target - ball.pos).normalize())
        ball.vel = ball.vel.rotate(clamp(offset, -max_turn, max_turn))

    def nearest_brick_center(self, position: pygame.Vector2):
        """Centre of the closest breakable brick, or None when none are left."""
        best = None
        best_distance = float("inf")
        for brick in self.bricks:
            if brick.steel:
                continue
            delta = pygame.Vector2(brick.rect.center) - position
            distance = delta.length_squared()
            if distance < best_distance:
                best, best_distance = pygame.Vector2(brick.rect.center), distance
        return best

    def move_balls(self, dt: float) -> bool:
        """Advance every ball; return True if any of them hit a brick."""
        touched = False
        for ball in list(self.balls):
            self.avoid_axis_lock(ball)
            steps = sub_steps(ball.vel, dt, max(ball.radius, 6))
            step_dt = dt / steps
            lost = False
            for _ in range(steps):
                ball.pos += ball.vel * step_dt
                self.collide_walls(ball)
                self.collide_paddle(ball)
                if self.collide_bricks(ball):
                    touched = True
                if ball.pos.y - ball.radius > S.HEIGHT:
                    lost = True
                    break
            ball.record_trail()
            if lost and ball in self.balls:
                self.balls.remove(ball)
        return touched

    def avoid_axis_lock(self, ball: Ball) -> None:
        """Nudge a ball away from a perfectly flat or perfectly vertical path.

        Two side-wall bounces can leave a ball travelling flat, and it would
        then bounce between the walls forever; a perfectly vertical ball can
        slip through the gap between two bricks and shuttle for minutes. A
        small component on both axes keeps every rally moving.
        """
        speed = ball.vel.length()
        if speed == 0.0:
            return
        minimum = speed * 0.18
        changed = False
        if abs(ball.vel.x) < minimum:
            if ball.vel.x != 0:
                ball.drift_sign = math.copysign(1.0, ball.vel.x)
            ball.vel.x = ball.drift_sign * minimum
            changed = True
        if abs(ball.vel.y) < minimum:
            ball.vel.y = -minimum if ball.vel.y <= 0 else minimum
            changed = True
        if changed:
            ball.vel = limit_speed(ball.vel, speed)

    def collide_walls(self, ball: Ball) -> None:
        radius = ball.radius
        if ball.pos.x - radius < S.PLAY_LEFT:
            ball.pos.x = S.PLAY_LEFT + radius
            ball.vel.x = abs(ball.vel.x)
            self.audio.play("wall")
        elif ball.pos.x + radius > S.PLAY_RIGHT:
            ball.pos.x = S.PLAY_RIGHT - radius
            ball.vel.x = -abs(ball.vel.x)
            self.audio.play("wall")
        if ball.pos.y - radius < S.HUD_HEIGHT:
            ball.pos.y = S.HUD_HEIGHT + radius
            ball.vel.y = abs(ball.vel.y)
            self.audio.play("wall")

    def collide_paddle(self, ball: Ball) -> None:
        if ball.vel.y <= 0 or not ball.rect.colliderect(self.paddle.rect):
            return
        ball.pos.y = self.paddle.rect.top - ball.radius
        ball.vel = bounce_off_paddle(ball.pos.x, self.paddle.rect,
                                    ball.vel.length())
        self.paddle.hit_flash = 1.0
        self.shake = max(self.shake, 2.5)
        self.audio.play("paddle")

    def collide_bricks(self, ball: Ball) -> bool:
        """Resolve the first brick hit this step; True when something was hit."""
        for brick in self.bricks:
            if not ball.rect.colliderect(brick.rect):
                continue
            if rect_hit_side(ball.rect, brick.rect) == "x":
                ball.vel.x = -ball.vel.x
                if ball.vel.x >= 0:
                    ball.pos.x = brick.rect.left - ball.radius
                else:
                    ball.pos.x = brick.rect.right + ball.radius
            else:
                ball.vel.y = -ball.vel.y
                if ball.vel.y >= 0:
                    ball.pos.y = brick.rect.top - ball.radius
                else:
                    ball.pos.y = brick.rect.bottom + ball.radius
            self.keep_inside(ball)
            self.damage_brick(brick)
            return True
        return False

    @staticmethod
    def keep_inside(ball: Ball) -> None:
        """Never let a bounce push the ball out through a wall.

        A brick flush against the arena edge can only be hit from one side, so
        pushing the ball out of its far face would put it outside the field and
        the wall clamp would shove it back in, an endless jitter.
        """
        radius = ball.radius
        ball.pos.x = clamp(ball.pos.x, S.PLAY_LEFT + radius,
                           S.PLAY_RIGHT - radius)
        ball.pos.y = clamp(ball.pos.y, S.HUD_HEIGHT + radius,
                           S.HEIGHT + radius)

    def damage_brick(self, brick: Brick) -> None:
        if brick.steel:
            brick.flash = 0.16
            self.shake = max(self.shake, 3.0)
            self.audio.play("steel")
            return

        self.score += score_for_brick(brick.max_hp)
        self.shake = max(self.shake, 4.0)
        if brick.damage():
            if brick in self.bricks:
                self.bricks.remove(brick)
            self.spawn_debris(brick)
            self.audio.play("break")
            self.bump_speed()
            self.maybe_drop(brick)
        else:
            self.audio.play("hit")

    def bump_speed(self) -> None:
        self.ball_speed = min(S.BALL_SPEED_MAX,
                              self.ball_speed + S.BALL_SPEED_GAIN)
        for ball in self.balls:
            ball.nudge_speed(self.ball_speed)

    def spawn_debris(self, brick: Brick) -> None:
        for _ in range(10):
            angle = self.rng.uniform(0, math.tau)
            speed = self.rng.uniform(60, 240)
            self.particles.append(Particle(
                pos=pygame.Vector2(brick.rect.center),
                vel=pygame.Vector2(math.cos(angle), math.sin(angle)) * speed,
                color=brick.color,
                life=self.rng.uniform(0.25, 0.6),
                max_life=0.6,
                size=self.rng.uniform(2.0, 4.0),
            ))

    def maybe_drop(self, brick: Brick) -> None:
        if self.rng.random() > S.POWERUP_DROP_CHANCE:
            return
        kind = pick_powerup(self.rng.random())
        self.powerups.append(PowerUp(brick.rect.center, kind))

    def update_powerups(self, dt: float) -> None:
        for item in list(self.powerups):
            item.update(dt)
            if item.rect.colliderect(self.paddle.rect):
                self.apply_powerup(item.kind)
                self.powerups.remove(item)
            elif item.rect.top > S.HEIGHT:
                self.powerups.remove(item)

    def apply_powerup(self, kind: str) -> None:
        self.audio.play("powerup")
        if kind == "expand":
            self.paddle.resize(self.paddle.rect.width + S.PADDLE_EXPAND_STEP)
        elif kind == "multi":
            self.spawn_extra_balls()
        elif kind == "slow":
            self.ball_speed = max(S.BALL_SPEED_FLOOR,
                                  self.ball_speed * S.BALL_SPEED_SLOW)
            for ball in self.balls:
                ball.nudge_speed(self.ball_speed)
        elif kind == "life":
            self.lives = min(S.MAX_LIVES, self.lives + 1)

    def spawn_extra_balls(self) -> None:
        if not self.balls:
            return
        source = self.balls[0]
        speed = source.vel.length() or self.ball_speed
        for angle in (26.0, -26.0):
            self.balls.append(source.clone_with_angle(angle, speed))

    # ------------------------------------------------------------------
    # flow
    # ------------------------------------------------------------------
    def level_complete(self) -> bool:
        return all(brick.steel for brick in self.bricks)

    def clear_level(self) -> None:
        self.powerups.clear()
        self.state_timer = 0.0
        self.audio.play("level")
        if self.level_index >= len(LEVELS) - 1:
            self.state = WIN
            self.banner = "ALL CLEAR"
            self.save_best()
        else:
            self.state = LEVEL_CLEAR
            self.banner = f"LEVEL {self.level_index + 1} CLEARED"

    def advance_level(self) -> None:
        self.load_level(self.level_index + 1)
        self.paddle.resize(S.PADDLE_WIDTH)
        self.attach_ball()
        self.state = READY

    def lose_life(self) -> None:
        self.lives -= 1
        self.shake = max(self.shake, 10.0)
        self.audio.play("lose")
        if self.lives <= 0:
            self.lives = 0
            self.state = GAME_OVER
            self.banner = "GAME OVER"
            self.save_best()
        else:
            self.attach_ball()
            self.state = PLAYING

    def save_best(self) -> None:
        if self.score > self.highscore:
            self.highscore = self.score
            save_highscore(self.highscore)

    # ------------------------------------------------------------------
    # rendering
    # ------------------------------------------------------------------
    def _make_backdrop(self) -> pygame.Surface:
        surface = pygame.Surface((S.WIDTH, S.HEIGHT)).convert()
        for y in range(S.HEIGHT):
            t = y / (S.HEIGHT - 1)
            color = tuple(int(S.BG_TOP[i] + (S.BG_BOTTOM[i] - S.BG_TOP[i]) * t)
                          for i in range(3))
            pygame.draw.line(surface, color, (0, y), (S.WIDTH, y))
        grid = (26, 22, 52)
        for x in range(S.PLAY_LEFT, S.PLAY_RIGHT + 1, 48):
            pygame.draw.line(surface, grid, (x, S.HUD_HEIGHT), (x, S.HEIGHT))
        for y in range(S.HUD_HEIGHT, S.HEIGHT + 1, 48):
            pygame.draw.line(surface, grid, (S.PLAY_LEFT, y), (S.PLAY_RIGHT, y))
        pygame.draw.rect(surface, (66, 58, 120),
                         (S.PLAY_LEFT - 2, S.HUD_HEIGHT - 2,
                          S.PLAY_RIGHT - S.PLAY_LEFT + 4,
                          S.HEIGHT - S.HUD_HEIGHT + 2), 2)
        return surface

    def glow_rect(self, color, rect: pygame.Rect, radius: int = 4,
                  thickness: int = 3, fill: float = 0.16) -> None:
        """Draw a neon tube: dim halos, a dark core and a bright outline."""
        for grow, factor in ((14, 0.13), (7, 0.32)):
            pygame.draw.rect(self.canvas, shade(color, factor),
                             rect.inflate(grow, grow),
                             border_radius=radius + grow // 3)
        pygame.draw.rect(self.canvas, shade(color, fill), rect,
                         border_radius=radius)
        pygame.draw.rect(self.canvas, color, rect, width=thickness,
                         border_radius=radius)

    def text(self, content: str, font, color, pos, anchor: str = "center",
             surface: pygame.Surface | None = None) -> pygame.Rect:
        image = font.render(content, True, color)
        rect = image.get_rect()
        setattr(rect, anchor, pos)
        (surface or self.canvas).blit(image, rect)
        return rect

    def draw(self) -> None:
        self.canvas.blit(self.backdrop, (0, 0))
        self.draw_bricks()
        self.draw_powerups()
        self.draw_particles()
        self.draw_paddle()
        self.draw_balls()
        self.draw_hud()
        self.draw_overlay()

        offset = (0, 0)
        if self.shake > 0.6:
            magnitude = int(self.shake)
            offset = (self.rng.randint(-magnitude, magnitude),
                      self.rng.randint(-magnitude, magnitude))
        self.screen.fill((0, 0, 0))
        self.screen.blit(self.canvas, offset)

    def draw_bricks(self) -> None:
        for brick in self.bricks:
            color = S.WHITE if brick.flash > 0 else brick.color
            self.glow_rect(color, brick.rect, radius=4,
                           fill=0.10 if brick.steel else 0.16)
            if brick.steel:
                inner = brick.rect.inflate(-14, -12)
                pygame.draw.line(self.canvas, shade(color, 0.45),
                                 (inner.left, inner.centery),
                                 (inner.right, inner.centery), 2)
            elif brick.hp < brick.max_hp:
                self.text(str(brick.hp), self.font_small, S.WHITE,
                          brick.rect.center)

    def draw_powerups(self) -> None:
        for item in self.powerups:
            self.glow_rect(item.color, item.rect, radius=9, thickness=3,
                           fill=0.35)
            self.text(item.label, self.font_small, S.WHITE,
                      item.rect.center)

    def draw_particles(self) -> None:
        for particle in self.particles:
            color = shade(particle.color, 0.4 + 0.6 * particle.fade)
            radius = max(1, int(particle.size * particle.fade))
            pygame.draw.circle(self.canvas, color,
                               (int(particle.pos.x), int(particle.pos.y)),
                               radius)

    def draw_paddle(self) -> None:
        color = S.WHITE if self.paddle.hit_flash > 0.55 else S.CYAN
        self.glow_rect(color, self.paddle.rect, radius=7, thickness=4,
                       fill=0.30)

    def draw_balls(self) -> None:
        for ball in self.balls:
            for index, point in enumerate(ball.trail):
                t = (index + 1) / (len(ball.trail) + 1)
                pygame.draw.circle(self.canvas,
                                   shade(S.CYAN, 0.2 + 0.45 * t),
                                   (int(point.x), int(point.y)),
                                   max(1, int(ball.radius * t * 0.85)))
            x, y = int(ball.pos.x), int(ball.pos.y)
            pygame.draw.circle(self.canvas, shade(S.CYAN, 0.22),
                               (x, y), ball.radius + 8)
            pygame.draw.circle(self.canvas, shade(S.CYAN, 0.5),
                               (x, y), ball.radius + 4)
            pygame.draw.circle(self.canvas, S.WHITE, (x, y), ball.radius)

    def draw_hud(self) -> None:
        pygame.draw.line(self.canvas, (74, 62, 136),
                         (S.PLAY_LEFT, S.HUD_HEIGHT - 8),
                         (S.PLAY_RIGHT, S.HUD_HEIGHT - 8), 2)
        self.text(f"SCORE {self.score:06d}", self.font_mid, S.WHITE,
                  (S.PLAY_LEFT + 6, 26), anchor="midleft")
        self.text(f"HI {max(self.score, self.highscore):06d}",
                  self.font_small, S.GREY, (S.PLAY_LEFT + 6, 56),
                  anchor="midleft")
        self.text(f"LEVEL {self.level_index + 1}/{len(LEVELS)}  "
                  f"{self.level.name.upper()}",
                  self.font_small, S.CYAN, (S.WIDTH // 2, 30))
        for index in range(self.lives):
            center_x = S.PLAY_RIGHT - 16 - index * 22
            self.glow_rect(S.RED, pygame.Rect(center_x - 6, 22, 12, 12),
                           radius=6)
        self.text("LIVES", self.font_small, S.GREY,
                  (S.PLAY_RIGHT - 6, 52), anchor="midright")

    def draw_overlay(self) -> None:
        if self.state == PLAYING:
            return

        veil = pygame.Surface((S.WIDTH, S.HEIGHT), pygame.SRCALPHA)
        veil.fill((8, 5, 24, 165))
        self.canvas.blit(veil, (0, 0))

        center_x = S.WIDTH // 2
        if self.state == READY:
            heading, tint = S.TITLE.upper(), S.WHITE
            lines = [
                "PRESS SPACE OR CLICK TO LAUNCH",
                "MOVE: ARROW KEYS / A D / MOUSE",
                "P PAUSE   M MUTE   R RESTART   ESC QUIT",
            ]
        elif self.state == PAUSED:
            heading, tint = "PAUSED", S.CYAN
            lines = ["P TO RESUME", "R TO RESTART"]
        elif self.state == LEVEL_CLEAR:
            heading, tint = self.banner, S.LIME
            lines = [f"SCORE {self.score:06d}", "SPACE TO CONTINUE"]
        elif self.state == WIN:
            heading, tint = self.banner, S.YELLOW
            lines = [f"FINAL SCORE {self.score:06d}",
                     f"BEST {self.highscore:06d}",
                     "SPACE TO PLAY AGAIN"]
        else:
            heading, tint = self.banner, S.RED
            lines = [f"SCORE {self.score:06d}",
                     f"BEST {self.highscore:06d}",
                     "SPACE TO PLAY AGAIN"]

        self.text(heading, self.font_big, shade(tint, 0.35),
                  (center_x + 3, S.HEIGHT // 2 - 66), surface=self.canvas)
        self.text(heading, self.font_big, tint,
                  (center_x, S.HEIGHT // 2 - 70), surface=self.canvas)
        for index, line in enumerate(lines):
            self.text(line, self.font_small, S.WHITE,
                      (center_x, S.HEIGHT // 2 - 6 + index * 28))

    # ------------------------------------------------------------------
    # loop
    # ------------------------------------------------------------------
    def step(self, dt: float) -> None:
        """Advance and redraw one frame (used by the headless smoke test)."""
        self.update(dt)
        self.draw()

    def run(self) -> None:
        while self.running:
            dt = min(self.clock.tick(S.FPS) / 1000.0, 1.0 / 30.0)
            self.handle_events()
            self.step(dt)
            pygame.display.flip()
        pygame.quit()


def main() -> None:
    Game().run()


if __name__ == "__main__":
    main()
