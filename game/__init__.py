"""Neon Breakout — a small arcade game built with Pygame."""

__version__ = "1.0.0"

from .app import main  # noqa: E402,F401  (re-exported for `python -m game`)

__all__ = ["main", "__version__"]
