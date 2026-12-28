# -*- coding: utf-8 -*-
"""测试公共设施：路径、离屏环境、临时存档与构造辅助。

所有测试模块都先 `import _support`，保证：
- 项目根目录在 `sys.path` 上（无论从哪个目录启动测试）；
- 显示与音频使用 dummy 驱动，测试不需要真实设备；
- 存档路径指向临时文件，绝不污染 `~/.subway_run_3d.json`。
"""

import os
import random
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
for _path in (SRC, ROOT):
    if os.path.isdir(_path) and _path not in sys.path:
        sys.path.insert(0, _path)

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

pygame.init()

from subwayrun.services import Services  # noqa: E402
from subwayrun.state import World  # noqa: E402

TMP_DIR = tempfile.mkdtemp(prefix="subwayrun_tests_")


def tmp_file(name):
    """临时目录下的文件路径。"""
    return os.path.join(TMP_DIR, name)


def new_world(**fields):
    """构造一个处于 playing 状态的 `World`，可覆盖任意字段。"""
    w = World()
    w.state = "playing"
    for k, v in fields.items():
        setattr(w, k, v)
    return w


def place_player(w, lane=1, y=0.0, rolling=0.0):
    """把玩家直接摆到指定车道与高度（跳过换道插值）。"""
    from subwayrun.config import LANES
    p = w.player
    p.lane = lane
    p.x = p.target_x = LANES[lane]
    p.y = y
    p.vy = 0.0
    p.ground = 0.0
    p.rolling = rolling
    return p


def quiet_services():
    """不带音效与存档的 `Services`，用于纯玩法测试。"""
    return Services()


def freeze_spawns(w):
    """把生成计时器推远，让 `advance()` 只做推进/回收，不生成新对象。"""
    w.next_spawn = 1.0e9
    w.next_boarding = 1.0e9
    return w


class RecordingSound:
    """记录播放请求的假音效。"""

    def __init__(self):
        self.enabled = True
        self.played = []

    def play(self, name):
        self.played.append(name)

    def toggle(self):
        self.enabled = not self.enabled
        return self.enabled


def seeded(seed):
    """返回把全局随机种子固定为 `seed` 的上下文管理器。"""

    class _Ctx:
        def __enter__(self):
            self.old = random.getstate()
            random.seed(seed)
            return self

        def __exit__(self, *exc):
            random.setstate(self.old)
            return False

    return _Ctx()


def make_surface():
    """离屏画布。"""
    from subwayrun.config import HEIGHT, WIDTH
    return pygame.Surface((WIDTH, HEIGHT))
