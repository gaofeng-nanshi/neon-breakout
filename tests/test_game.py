"""Headless tests that actually run the game loop.

The window and audio drivers are forced to SDL's dummy backends and ``HOME`` is
pointed at a temporary directory, so the suite runs on CI or a server with no
display and never touches the real high-score file.
"""

from __future__ import annotations

import os
import tempfile
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ["HOME"] = tempfile.mkdtemp(prefix="neon-breakout-test-")

import pygame  # noqa: E402

from game import settings as S  # noqa: E402
from game.app import (  # noqa: E402
    GAME_OVER,
    LEVEL_CLEAR,
    PLAYING,
    READY,
    Game,
)
from game.entities import PowerUp  # noqa: E402

DT = 1.0 / 60.0


class GameTestCase(unittest.TestCase):
    def setUp(self):
        self.game = Game()

    def tearDown(self):
        pygame.quit()

    def run_frames(self, count: int, dt: float = DT) -> None:
        for _ in range(count):
            self.game.step(dt)

    def launch(self) -> None:
        self.game.on_action()
        self.assertFalse(self.game.stuck, "the ball should have launched")


class SetupTests(GameTestCase):
    def test_new_game_is_ready_with_full_lives(self):
        self.assertEqual(self.game.state, READY)
        self.assertEqual(self.game.lives, S.START_LIVES)
        self.assertEqual(self.game.score, 0)

    def test_level_one_builds_the_expected_bricks(self):
        expected = {"1": 0, "2": 0, "3": 0}
        for row in self.game.level.rows:
            for char in row:
                if char in expected:
                    expected[char] += 1
        counted = {"1": 0, "2": 0, "3": 0}
        for brick in self.game.bricks:
            if not brick.steel:
                counted[str(brick.max_hp)] += 1
        self.assertEqual(counted, expected)
        self.assertEqual(len(self.game.bricks), sum(expected.values()))

    def test_ball_sits_on_the_paddle_before_launch(self):
        ball = self.game.balls[0]
        self.assertAlmostEqual(ball.pos.x, self.game.paddle.rect.centerx, delta=1)
        self.assertLess(ball.pos.y, self.game.paddle.rect.top)


class PlayTests(GameTestCase):
    def test_launching_starts_play_and_moves_the_ball(self):
        self.launch()
        self.assertEqual(self.game.state, PLAYING)
        start = self.game.balls[0].pos.copy()
        self.run_frames(10)
        self.assertGreater((self.game.balls[0].pos - start).length(), 1.0)

    def test_ball_stays_inside_the_arena_for_a_long_run(self):
        self.launch()
        for _ in range(900):
            self.game.step(DT)
            for ball in self.game.balls:
                self.assertGreaterEqual(ball.pos.x, S.PLAY_LEFT - 1)
                self.assertLessEqual(ball.pos.x, S.PLAY_RIGHT + 1)
                self.assertGreaterEqual(ball.pos.y, S.HUD_HEIGHT - 1)
            if self.game.state != PLAYING:
                break

    def test_rendering_a_frame_never_raises(self):
        self.launch()
        self.run_frames(30)
        self.game.toggle_pause()
        self.game.draw()
        self.game.toggle_pause()
        self.game.draw()

    def test_paddle_stops_at_the_walls(self):
        self.game.paddle.move_to(-5000)
        self.assertEqual(self.game.paddle.rect.left, S.PLAY_LEFT)
        self.game.paddle.move_to(5000)
        self.assertEqual(self.game.paddle.rect.right, S.PLAY_RIGHT)


class BrickTests(GameTestCase):
    def test_destroying_a_brick_adds_score_and_debris(self):
        brick = next(b for b in self.game.bricks if not b.steel)
        before = len(self.game.bricks)
        self.game.damage_brick(brick)
        self.assertGreater(self.game.score, 0)
        self.assertEqual(len(self.game.bricks), before - 1)
        self.assertTrue(self.game.particles)

    def test_steel_takes_no_damage_and_gives_no_score(self):
        steel = next((b for b in self.game.bricks if b.steel), None)
        if steel is None:
            self.skipTest("level one has no steel blocks")
        score = self.game.score
        self.game.damage_brick(steel)
        self.assertIn(steel, self.game.bricks)
        self.assertEqual(self.game.score, score)

    def test_clearing_every_brick_finishes_the_level(self):
        self.launch()
        self.game.bricks = [b for b in self.game.bricks if b.steel]
        self.game.step(DT)
        self.assertEqual(self.game.state, LEVEL_CLEAR)
        self.assertGreater(self.game.lives, 0)


class PowerUpTests(GameTestCase):
    def test_expand_widens_the_paddle_within_limits(self):
        width = self.game.paddle.rect.width
        self.game.apply_powerup("expand")
        self.assertGreater(self.game.paddle.rect.width, width)
        for _ in range(40):
            self.game.apply_powerup("expand")
        self.assertLessEqual(self.game.paddle.rect.width, S.PADDLE_MAX_WIDTH)

    def test_multi_adds_two_balls(self):
        self.launch()
        before = len(self.game.balls)
        self.game.apply_powerup("multi")
        self.assertEqual(len(self.game.balls), before + 2)

    def test_slow_shrinks_speed_but_not_below_the_floor(self):
        self.launch()
        for _ in range(30):
            self.game.apply_powerup("slow")
        self.assertGreaterEqual(self.game.ball_speed, S.BALL_SPEED_FLOOR)
        for ball in self.game.balls:
            self.assertGreaterEqual(ball.vel.length(),
                                    S.BALL_SPEED_FLOOR - 1e-6)

    def test_life_is_capped(self):
        self.game.lives = S.MAX_LIVES
        self.game.apply_powerup("life")
        self.assertEqual(self.game.lives, S.MAX_LIVES)

    def test_catching_a_capsule_consumes_it(self):
        self.launch()
        item = PowerUp(self.game.paddle.rect.center, "expand")
        self.game.powerups.append(item)
        self.game.update_powerups(DT)
        self.assertNotIn(item, self.game.powerups)


class LifecycleTests(GameTestCase):
    def test_losing_the_ball_costs_a_life_and_reattaches(self):
        self.launch()
        self.game.balls[0].pos.update(self.game.paddle.rect.centerx,
                                      S.HEIGHT - 2)
        self.game.balls[0].vel.update(0, 600)
        self.run_frames(4)
        self.assertEqual(self.game.lives, S.START_LIVES - 1)
        self.assertTrue(self.game.stuck)
        self.assertEqual(len(self.game.balls), 1)

    def test_running_out_of_lives_ends_the_game(self):
        self.game.lives = 1
        self.launch()
        self.game.balls[0].pos.update(S.WIDTH // 2, S.HEIGHT - 1)
        self.game.balls[0].vel.update(0, 800)
        self.run_frames(4)
        self.assertEqual(self.game.state, GAME_OVER)

    def test_restart_clears_the_score_and_lives(self):
        self.launch()
        self.game.score = 1234
        self.game.lives = 1
        self.game.reset()
        self.assertEqual(self.game.score, 0)
        self.assertEqual(self.game.lives, S.START_LIVES)
        self.assertEqual(self.game.level_index, 0)
        self.assertEqual(self.game.state, READY)

    def test_advancing_a_level_resets_the_paddle_width(self):
        self.game.apply_powerup("expand")
        self.game.advance_level()
        self.assertEqual(self.game.paddle.rect.width, S.PADDLE_WIDTH)
        self.assertEqual(self.game.level_index, 1)
        self.assertTrue(self.game.stuck)


class AntiStallTests(GameTestCase):
    def test_idle_ball_is_recalled_after_a_stalemate(self):
        self.launch()
        self.game.balls[0].pos.update(S.WIDTH // 2, S.HEIGHT // 2)
        self.game.balls[0].vel.update(0, 0)
        for _ in range(int(6.5 * 60)):
            self.game.step(DT)
        self.assertTrue(self.game.stuck)
        self.assertTrue(self.game.aim_next_launch)
        self.assertAlmostEqual(self.game.balls[0].pos.x,
                               self.game.paddle.rect.centerx, delta=1)

    def test_aim_flag_is_cleared_by_the_next_launch(self):
        self.game.aim_next_launch = True
        self.launch()
        self.assertFalse(self.game.aim_next_launch)


if __name__ == "__main__":
    unittest.main()
