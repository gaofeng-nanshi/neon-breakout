"""Level layouts, written as tiny ASCII maps.

One character per brick column::

    '.'  empty
    '1'  brick that takes one hit
    '2'  brick that takes two hits
    '3'  brick that takes three hits
    '#'  steel block, indestructible

Add a level by appending a :class:`Level` to ``LEVELS`` -- nothing else needs
to change.
"""

from __future__ import annotations

from dataclasses import dataclass

BRICK_CHARS = "123"
STEEL_CHAR = "#"


@dataclass(frozen=True)
class Level:
    """A single stage: a name, its rows and how much faster it plays."""

    name: str
    rows: tuple[str, ...]
    speed_scale: float = 1.0

    def breaches(self) -> int:
        """Number of destructible bricks that have to be cleared."""
        return sum(row.count(ch) for row in self.rows for ch in BRICK_CHARS)

    def is_clear(self, remaining_rows: list[str]) -> bool:
        """True when no destructible brick is left in *remaining_rows*."""
        return not any(ch in BRICK_CHARS for row in remaining_rows for ch in row)


LEVELS: tuple[Level, ...] = (
    Level(
        name="First Light",
        rows=(
            "111111111111",
            "111111111111",
            ".1111111111.",
        ),
        speed_scale=1.0,
    ),
    Level(
        name="Crossfire",
        rows=(
            "...1....1...",
            "..22....22..",
            ".333....333.",
            "..22....22..",
            "...1....1...",
        ),
        speed_scale=1.08,
    ),
    Level(
        name="Fortress",
        rows=(
            "111111111111",
            "22##2222##22",
            "333333333333",
            "22##2222##22",
            "111111111111",
        ),
        speed_scale=1.16,
    ),
)
