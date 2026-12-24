"""Procedurally generated sound effects.

The game ships no audio files: each blip is a few milliseconds of PCM built
from scratch, so the repository stays pure source code. If no audio device is
available the game simply plays silently.
"""

from __future__ import annotations

import array
import math

import pygame

SAMPLE_RATE = 22050


def _tone(
    freq: float,
    ms: float,
    volume: float = 0.4,
    shape: str = "square",
    sweep: float = 0.0,
) -> bytes:
    """Build a one-shot mono 16-bit PCM buffer.

    ``sweep`` bends the pitch over the note (a negative value falls, which is
    what a "lose a life" sound wants).
    """
    count = max(1, int(SAMPLE_RATE * ms / 1000.0))
    samples = array.array("h")
    phase = 0.0
    for i in range(count):
        t = i / count
        freq_now = max(20.0, freq * (1.0 + sweep * t))
        phase += 2.0 * math.pi * freq_now / SAMPLE_RATE
        if shape == "sine":
            wave = math.sin(phase)
        elif shape == "tri":
            wave = 2.0 * abs(2.0 * (phase / (2.0 * math.pi) % 1.0) - 1.0) - 1.0
        else:
            wave = 1.0 if math.sin(phase) >= 0.0 else -1.0
        envelope = (1.0 - t) ** 1.7
        samples.append(int(15000 * volume * envelope * wave))
    return samples.tobytes()


class Audio:
    """Small wrapper that never raises when sound is unavailable."""

    def __init__(self) -> None:
        self.enabled = False
        self.muted = False
        self.sounds: dict[str, pygame.mixer.Sound] = {}
        try:
            pygame.mixer.quit()
            pygame.mixer.init(frequency=SAMPLE_RATE, size=-16, channels=1,
                              buffer=512)
        except pygame.error:
            return
        recipes = {
            "wall": dict(freq=300, ms=40, volume=0.18),
            "paddle": dict(freq=520, ms=60, volume=0.24, shape="tri"),
            "hit": dict(freq=700, ms=45, volume=0.20),
            "break": dict(freq=880, ms=90, volume=0.26, sweep=-0.45),
            "steel": dict(freq=180, ms=70, volume=0.22, shape="sine"),
            "powerup": dict(freq=620, ms=130, volume=0.24, sweep=0.9,
                            shape="sine"),
            "lose": dict(freq=240, ms=320, volume=0.26, sweep=-0.7,
                         shape="tri"),
            "level": dict(freq=440, ms=260, volume=0.24, sweep=0.6,
                          shape="sine"),
        }
        try:
            self.sounds = {name: pygame.mixer.Sound(buffer=_tone(**recipe))
                           for name, recipe in recipes.items()}
        except (pygame.error, ValueError):
            self.sounds = {}
            return
        self.enabled = True

    def play(self, name: str) -> None:
        if self.muted:
            return
        sound = self.sounds.get(name)
        if sound is not None:
            sound.play()

    def toggle(self) -> bool:
        """Mute or unmute; returns True when sound is now audible."""
        self.muted = not self.muted
        if self.muted:
            try:
                pygame.mixer.stop()
            except pygame.error:
                pass
        return not self.muted
