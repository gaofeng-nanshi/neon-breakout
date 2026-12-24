# Neon Breakout

A complete little arcade game in pure Python + Pygame. **No image or audio
assets**: every glow, spark and blip is generated in code at runtime, so the
whole game is readable source you can fork and remix.

![Neon Breakout gameplay](https://aka.doubaocdn.com/s/tUiBv9d5pd)

## Play it

```bash
git clone https://github.com/gaofeng-nanshi/neon-breakout.git
cd neon-breakout

python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python main.py
```

Requires Python 3.9+ (3.10+ recommended). `requirements.txt` installs
`pygame-ce`; the classic `pygame>=2.1` package works the same way — the code
just does `import pygame`.

## Controls

| Key | Action |
| --- | --- |
| `←` `→` / `A` `D` / mouse | Move the paddle |
| `Space` / `Enter` / left click | Launch the ball, continue, play again |
| `P` | Pause / resume |
| `M` | Mute / unmute |

## What is in it

- **3 hand-made levels** that ramp from a gentle warm-up to a steel-plated
  fortress, with a small speed increase per stage.
- **Bricks with 1–3 hit points**, colour-coded, showing their remaining health
  once chipped. Tougher bricks score more.
- **Indestructible steel blocks** that spark and clang instead of breaking.
- **4 power-ups** dropped by broken bricks — `W` wider paddle, `3` multiball,
  `S` slow motion, `+` an extra life. Weighted, so wide-paddle shows up most.
- **Paddle steering**: where the ball lands on the paddle decides the outgoing
  angle (up to 60° from vertical), so you can aim instead of hoping.
- **Game feel**: neon glow layers, motion trails, debris particles, screen
  shake, and procedurally synthesised sound effects with automatic silent
  fallback when no audio device exists.
- **High score** persisted to `~/.neon_breakout/highscore.json`.
- **Anti-stall guard**: if a ball shuttles for seconds without scoring, it is
  eased towards the nearest brick and, if that fails, recalled to the paddle, so
  a rally can never get stuck in a corner.

## Project layout

```
neon-breakout/
├── main.py              # entry point
├── game/
│   ├── __init__.py
│   ├── app.py           # states, main loop, collision, rendering
│   ├── audio.py         # procedural sound effects
│   ├── core.py          # pure gameplay maths (unit-tested, no window)
│   ├── entities.py      # paddle, ball, brick, power-up, particle
│   ├── levels.py        # levels as ASCII maps
│   └── settings.py      # every tunable constant and colour
├── tests/
│   ├── __init__.py
│   ├── test_core.py     # maths: bounces, hit sides, power-up weights, levels
│   └── test_game.py     # headless runs of the real game loop
├── requirements.txt
├── LICENSE
└── README.md
```

The split is deliberate: `core.py` holds the rules as pure functions with no
Pygame window involved, so the hard parts (collision axis, paddle angles,
speed limits) can be tested in milliseconds. `app.py` owns everything that
needs a display, a clock or a sound card.

## How the visuals work

There are no sprites. Each brick, the paddle and each power-up is drawn as a
"neon tube": two dimmer, slightly larger rectangles act as the halo, then a
dark core, then a bright 3 px outline. Circles do the same job for the ball,
with the last few positions kept as a fading trail. The backdrop is a vertical
gradient with a faint grid, rendered once at start-up and blitted every frame.

Sounds are a few milliseconds of 16-bit PCM built from square, triangle or sine
waves with an exponential decay envelope — a falling pitch for losing a life, a
rising one for clearing a level. If `pygame.mixer` cannot open a device, the
game keeps running silently.

## Adding a level

Levels are ASCII maps, one character per brick column:

```python
# game/levels.py
Level(
    name="Your Level",
    rows=(
        "111111111111",   # 1 hit
        "222222222222",   # 2 hits
        "333333333333",   # 3 hits
        "##11111111##",   # steel, indestructible
    ),
    speed_scale=1.10,
),
```

Append it to `LEVELS` and it is picked up automatically. Rules of thumb: keep
every row exactly `settings.BRICK_COLS` wide, at most `BRICK_ROWS_MAX` rows, and
avoid a single steel block with small gaps around it — the ball can rattle there
for a while.

## Tests

```bash
python -m unittest discover -s tests -t .
```

45 tests, no display needed — the headless suite forces SDL's dummy video and
audio drivers and points `HOME` at a temporary directory:

```bash
SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python -m unittest discover -s tests -t .
```

They cover the bounce maths, the hit-side decision, power-up weighting, level
integrity, and full runs of the real loop: launching, losing a life, clearing a
level, catching a capsule and ending the game.

## 中文说明

这是一款用 Python + Pygame 写的完整打砖块小游戏，**没有任何图片和音频素材**：
霓虹发光、粒子、音效全部由代码实时生成，仓库里只有源码。

```bash
pip install -r requirements.txt
python main.py
```

- 方向键 / `A` `D` / 鼠标移动挡板，`空格` 或鼠标左键发球，`P` 暂停，`M` 静音。
- 砖块分 1–3 层硬度，颜色区分，打伤后显示剩余层数；灰色钢铁块打不碎。
- 打碎砖块会掉落道具：`W` 加宽挡板、`3` 分裂多球、`S` 减速、`+` 加一条命。
- 球落在挡板的不同位置会以不同角度弹出（最大 60°），所以可以主动瞄准。
- 最高分保存在 `~/.neon_breakout/highscore.json`。
- 连续几秒没有得分时，球会自动被引导向最近的砖块，必要时召回挡板上，避免
  卡在角落里干等。
- 关卡用字符地图定义，在 `game/levels.py` 里加一个 `Level(...)` 即可扩关。

运行测试：`python -m unittest discover -s tests -t .`（无需显示器）。

## License

MIT — see [LICENSE](LICENSE). Have fun, and if you build something with it I'd
love to know.
