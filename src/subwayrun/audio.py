# -*- coding: utf-8 -*-
"""程序化音效：不引入任何外部音频文件；音频不可用时静默降级。

六种音效全部在内存里合成（正弦扫频 + 衰减包络，撞车音叠加噪声）。
混音器初始化失败或系统没有声卡时 `ok=False`，`play()` 变成空操作，
游戏流程不受影响。
"""

import math
import random

import pygame

from .log import get_logger

log = get_logger(__name__)


class SoundBank:
    RATE = 22050

    def __init__(self, enabled=True):
        self.enabled = bool(enabled)
        self.ok = False
        self.sounds = {}
        try:
            if pygame.mixer.get_init() is None:
                pygame.mixer.init(frequency=self.RATE, size=-8, channels=1, buffer=256)
            self.ok = pygame.mixer.get_init() is not None
        except Exception as exc:
            log.warning("混音器不可用，音效降级为静音: %s", exc)
            self.ok = False
        if self.ok:
            spec = {
                "coin": (880, 1320, 0.09, 0.0),
                "power": (420, 1180, 0.26, 0.0),
                "jump": (260, 480, 0.10, 0.0),
                "roll": (210, 110, 0.12, 0.0),
                "crash": (190, 45, 0.34, 0.75),
                "board": (640, 280, 0.18, 0.0),
            }
            for name, (f0, f1, dur, noise) in spec.items():
                try:
                    self.sounds[name] = pygame.mixer.Sound(buffer=self._wave(f0, f1, dur, noise))
                except Exception as exc:
                    log.warning("合成音效 %s 失败，静音降级: %s", name, exc)
                    self.ok = False
                    break

    def _wave(self, f0, f1, dur, noise=0.0):
        n = int(self.RATE * dur)
        buf = bytearray(n)
        for i in range(n):
            u = i / max(1, n - 1)
            f = f0 + (f1 - f0) * u
            env = (1.0 - u) ** 1.4
            if noise:
                v = random.uniform(-1.0, 1.0) * noise * env
            else:
                v = math.sin(2.0 * math.pi * f * (i / self.RATE)) * env
            buf[i] = max(0, min(255, 128 + int(105 * v)))
        return bytes(buf)

    def play(self, name):
        if not (self.enabled and self.ok):
            return
        snd = self.sounds.get(name)
        if snd is not None:
            try:
                snd.play()
            except Exception as exc:
                log.debug("播放音效 %s 失败: %s", name, exc)

    def toggle(self):
        self.enabled = not self.enabled
        return self.enabled
