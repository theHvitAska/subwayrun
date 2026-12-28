# -*- coding: utf-8 -*-
"""一局游戏的运行时状态。

`World` 是**唯一的状态容器**：玩法层（生成、推进、道具、碰撞、特效）只读写它，
渲染层与 HUD 只读它。它不依赖 pygame 显示、字体、音频，因此可以在离屏环境里
直接构造并做单元测试。

字段分三类：
- 进度：`state` / `travel` / `dist` / `speed` / `score` / `coins` / `combo`
- 对象表：`obstacles` / `coin_list` / `pickups` / `ramps` / `particles`
- 表现辅助：`shake` / `flash` / `toast` / `hint` / `cam_*` 等（只影响画面）

`best` 与 `tutorial_done` 属于跨局持久信息，由 `storage` 负责落盘，
这里只保存当前值，`reset()` 不会清掉它们。
"""

from conf.config import CAM_PITCH, COMBO_MAX, COMBO_STEP, POWER_TIME, SPEED_BASE
from .entities import Player


class World:
    __slots__ = (
        "player", "best", "tutorial_done",
        "state", "travel", "dist", "speed", "coins", "score",
        "obstacles", "coin_list", "particles", "next_spawn",
        "shake", "dead_t", "time", "flash", "cam_x", "cam_roll", "cam_pitch",
        "new_record", "toast", "toast_t", "pickups", "ramps", "next_boarding",
        "on_train", "power", "invuln", "combo", "combo_t",
        "hint", "hint_t", "hint_stage",
    )

    def __init__(self):
        self.player = Player()
        self.best = 0
        self.tutorial_done = False
        self.reset()

    def reset(self):
        self.state = "menu"
        self.travel = 0.0
        self.dist = 0.0
        self.speed = SPEED_BASE
        self.coins = 0
        self.score = 0
        self.obstacles = []
        self.coin_list = []
        self.particles = []
        self.player.reset()
        self.next_spawn = 55.0
        self.shake = 0.0
        self.dead_t = 0.0
        self.time = 0.0
        self.flash = 0.0
        self.cam_x = 0.0
        self.cam_roll = 0.0
        self.cam_pitch = CAM_PITCH
        self.new_record = False
        self.toast = ""
        self.toast_t = 0.0
        self.pickups = []
        self.ramps = []
        self.next_boarding = 110.0
        self.on_train = False
        self.power = {k: 0.0 for k in POWER_TIME}
        self.invuln = 0.0
        self.combo = 0
        self.combo_t = 0.0
        self.hint = ""
        self.hint_t = 0.0
        self.hint_stage = 0

    # ---- 派生量 ----
    @property
    def multiplier(self):
        combo_mult = 1 + min(COMBO_MAX, self.combo // COMBO_STEP)
        return combo_mult * (2 if self.power.get("x2", 0.0) > 0.0 else 1)

    @property
    def current_score(self):
        m = self.multiplier
        return int(self.dist) * m + self.coins * 10 * m
