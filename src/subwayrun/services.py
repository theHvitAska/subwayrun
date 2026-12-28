# -*- coding: utf-8 -*-
"""跨模块副作用的唯一出口。

玩法层（碰撞、道具、输入）需要"播放音效"和"写存档"这两件与外界打交道的事，
但不应该直接依赖 `Game`。这里用一个很窄的门面把它们挡在外面：

- `play(name)`：播放音效，没有音频设备时静默；
- `save()`：请求持久化，具体写盘逻辑由外部注入；
- `toggle_sound()`：切换静音并立即落盘。

单元测试里可以构造 `Services()`（两个依赖都为空），玩法层就变成纯函数。
"""

from .log import get_logger

log = get_logger(__name__)


class Services:
    __slots__ = ("sound", "_persist")

    def __init__(self, sound=None, persist=None):
        self.sound = sound
        self._persist = persist

    def play(self, name):
        if self.sound is not None:
            self.sound.play(name)

    def save(self):
        if self._persist is None:
            return
        try:
            self._persist()
        except Exception as exc:      # 存档失败绝不能影响主流程
            log.warning("存档失败: %s", exc)

    def toggle_sound(self):
        if self.sound is None:
            return False
        on = self.sound.toggle()
        self.save()
        return on
