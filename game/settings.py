"""Tunable constants: window size, layout, palette and gameplay values.

Everything the game looks like or feels like is decided here, so the rest of
the code stays free of magic numbers.
"""

from __future__ import annotations

# --- window -------------------------------------------------------------
TITLE = "Neon Breakout"
WIDTH = 960
HEIGHT = 640
FPS = 120

# --- playing field ------------------------------------------------------
HUD_HEIGHT = 78
PLAY_LEFT = 32
PLAY_RIGHT = WIDTH - 32
PLAY_TOP = HUD_HEIGHT + 26   # leave the ball room to pass above the bricks

# --- bricks -------------------------------------------------------------
BRICK_COLS = 12
BRICK_ROWS_MAX = 8
BRICK_WIDTH = 66
BRICK_HEIGHT = 24
BRICK_GAP = 4

BRICK_OFFSET_X = (PLAY_RIGHT - PLAY_LEFT
                  - (BRICK_COLS * BRICK_WIDTH
                     + (BRICK_COLS - 1) * BRICK_GAP)) // 2

# --- paddle -------------------------------------------------------------
PADDLE_WIDTH = 132
PADDLE_HEIGHT = 14
PADDLE_SPEED = 640          # px per second with the arrow keys
PADDLE_BOTTOM_GAP = 54
PADDLE_MIN_WIDTH = 72
PADDLE_MAX_WIDTH = 236
PADDLE_EXPAND_STEP = 34

# --- ball ---------------------------------------------------------------
BALL_RADIUS = 9
BALL_SPEED_START = 420      # px per second
BALL_SPEED_MAX = 880
BALL_SPEED_GAIN = 7         # added to the target speed after each brick
BALL_SPEED_SLOW = 0.8       # multiplier for the "slow" power-up
BALL_SPEED_FLOOR = 260

# --- rules --------------------------------------------------------------
START_LIVES = 3
MAX_LIVES = 5
POINTS_PER_BRICK = 10
POWERUP_DROP_CHANCE = 0.16  # probability that a destroyed brick drops one
POWERUP_FALL_SPEED = 165
POWERUP_SIZE = 26

# --- palette ------------------------------------------------------------
BG_TOP = (10, 8, 30)
BG_BOTTOM = (34, 10, 52)
WHITE = (246, 246, 255)
GREY = (120, 124, 150)
CYAN = (0, 238, 255)
MAGENTA = (255, 62, 214)
YELLOW = (255, 214, 68)
LIME = (146, 255, 112)
ORANGE = (255, 142, 62)
RED = (255, 72, 92)
STEEL = (152, 162, 205)

BRICK_COLORS = {1: MAGENTA, 2: ORANGE, 3: CYAN}
POWERUP_COLORS = {
    "expand": LIME,
    "multi": YELLOW,
    "slow": CYAN,
    "life": RED,
}
POWERUP_LABELS = {
    "expand": "W",
    "multi": "3",
    "slow": "S",
    "life": "+",
}
