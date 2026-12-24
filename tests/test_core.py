"""Unit tests for the pure gameplay maths in :mod:`game.core` and the levels."""

from __future__ import annotations

import math
import unittest

import pygame

from game import settings as S
from game.core import (
    bounce_off_paddle,
    clamp,
    launch_velocity,
    limit_speed,
    pick_powerup,
    rect_hit_side,
    score_for_brick,
    sub_steps,
)
from game.levels import BRICK_CHARS, LEVELS, STEEL_CHAR


class ClampTests(unittest.TestCase):
    def test_inside_range_is_untouched(self):
        self.assertEqual(clamp(5, 0, 10), 5)

    def test_below_and_above_are_pinned(self):
        self.assertEqual(clamp(-3, 0, 10), 0)
        self.assertEqual(clamp(99, 0, 10), 10)


class SpeedTests(unittest.TestCase):
    def test_limit_speed_keeps_the_heading(self):
        velocity = pygame.Vector2(30, -40)      # length 50
        result = limit_speed(velocity, 200)
        self.assertAlmostEqual(result.length(), 200, places=6)
        self.assertAlmostEqual(result.normalize().x, 0.6, places=6)
        self.assertLess(result.y, 0)

    def test_limit_speed_handles_a_stopped_ball(self):
        result = limit_speed(pygame.Vector2(0, 0), 300)
        self.assertAlmostEqual(result.length(), 300, places=6)
        self.assertLess(result.y, 0, "a stopped ball should point upwards")

    def test_launch_velocity_points_upward(self):
        for angle in (-0.9, -0.2, 0.0, 0.5, 0.9):
            velocity = launch_velocity(angle, 400)
            self.assertLess(velocity.y, -0.2 * 400)
            self.assertAlmostEqual(velocity.length(), 400, places=6)


class PaddleBounceTests(unittest.TestCase):
    def setUp(self):
        self.paddle = pygame.Rect(0, 0, 120, 14)
        self.paddle.centerx = 500

    def test_centre_hit_sends_the_ball_straight_up(self):
        velocity = bounce_off_paddle(500, self.paddle, 400)
        self.assertAlmostEqual(velocity.x, 0, places=6)
        self.assertAlmostEqual(velocity.y, -400, places=6)

    def test_right_half_pushes_right_and_left_half_pushes_left(self):
        self.assertGreater(bounce_off_paddle(540, self.paddle, 400).x, 0)
        self.assertLess(bounce_off_paddle(460, self.paddle, 400).x, 0)

    def test_angle_is_capped_outside_the_paddle(self):
        edge = bounce_off_paddle(5000, self.paddle, 400)
        self.assertAlmostEqual(edge.length(), 400, places=6)
        angle = math.degrees(math.atan2(abs(edge.x), abs(edge.y)))
        self.assertAlmostEqual(angle, 60.0, places=4)

    def test_speed_is_preserved(self):
        velocity = bounce_off_paddle(512, self.paddle, 655)
        self.assertAlmostEqual(velocity.length(), 655, places=6)


class HitSideTests(unittest.TestCase):
    def setUp(self):
        self.brick = pygame.Rect(100, 100, 60, 24)

    def test_no_overlap_returns_none(self):
        self.assertIsNone(rect_hit_side(pygame.Rect(0, 0, 10, 10), self.brick))

    def test_hit_from_above_reports_y(self):
        ball = pygame.Rect(120, 92, 18, 18)      # 16px inside on y, 2px on x
        self.assertEqual(rect_hit_side(ball, self.brick), "y")

    def test_hit_from_the_left_reports_x(self):
        ball = pygame.Rect(92, 110, 18, 18)      # 10px inside on x, 14px on y
        self.assertEqual(rect_hit_side(ball, self.brick), "x")


class SubStepTests(unittest.TestCase):
    def test_slow_ball_gets_a_single_step(self):
        self.assertEqual(sub_steps(pygame.Vector2(0, -300), 1 / 120, 9), 1)

    def test_fast_ball_is_split_so_it_moves_less_than_max_move(self):
        steps = sub_steps(pygame.Vector2(0, -900), 1 / 60, 9)
        self.assertGreaterEqual(steps, 2)
        self.assertLessEqual(900 * (1 / 60) / steps, 9)

    def test_zero_velocity_never_returns_zero(self):
        self.assertEqual(sub_steps(pygame.Vector2(0, 0), 1 / 60, 9), 1)


class PowerUpTests(unittest.TestCase):
    def test_every_roll_maps_to_a_known_kind(self):
        for step in range(1000):
            kind = pick_powerup(step / 1000)
            self.assertIn(kind, S.POWERUP_COLORS)

    def test_weights_follow_the_declared_order(self):
        self.assertEqual(pick_powerup(0.0), "expand")
        self.assertEqual(pick_powerup(0.999), "life")

    def test_expand_is_the_most_common(self):
        counts = {"expand": 0, "multi": 0, "slow": 0, "life": 0}
        for step in range(400):
            counts[pick_powerup(step / 400)] += 1
        self.assertEqual(counts["expand"], 160)
        self.assertGreater(counts["expand"], counts["life"])


class ScoreTests(unittest.TestCase):
    def test_tougher_bricks_are_worth_more(self):
        self.assertEqual(score_for_brick(1), 10)
        self.assertEqual(score_for_brick(3), 30)

    def test_zero_or_negative_hp_still_scores(self):
        self.assertEqual(score_for_brick(0), 10)


class LevelTests(unittest.TestCase):
    def test_levels_are_consistent(self):
        for level in LEVELS:
            self.assertTrue(level.name)
            self.assertGreater(level.breaches(), 0)
            for row in level.rows:
                self.assertEqual(len(row), S.BRICK_COLS,
                                 f"{level.name}: row {row!r} is the wrong width")
                for char in row:
                    self.assertTrue(char in BRICK_CHARS
                                    or char in ". " + STEEL_CHAR,
                                    f"{level.name}: unknown tile {char!r}")

    def test_no_level_is_taller_than_the_brick_area(self):
        for level in LEVELS:
            self.assertLessEqual(len(level.rows), S.BRICK_ROWS_MAX)

    def test_bricks_stay_inside_the_playfield(self):
        for level in LEVELS:
            bottom = (S.PLAY_TOP + len(level.rows) * (S.BRICK_HEIGHT + S.BRICK_GAP))
            self.assertLess(bottom, S.HEIGHT - S.PADDLE_BOTTOM_GAP,
                            f"{level.name} bricks reach the paddle")

    def test_clear_detection_ignores_steel(self):
        level = LEVELS[-1]
        rows = ["#" * S.BRICK_COLS] * len(level.rows)
        self.assertTrue(level.is_clear(rows))
        self.assertFalse(level.is_clear(list(level.rows)))


if __name__ == "__main__":
    unittest.main()
