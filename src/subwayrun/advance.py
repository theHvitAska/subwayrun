# -*- coding: utf-8 -*-
"""世界推进：里程前进、对象回收、生成触发、迎面列车运动、速度曲线。

`advance(w, dt)` 是单文件版本 `Game.scroll` 的等价实现，执行顺序逐句保持：
前进 → 回收 → 触发普通障碍生成 → 触发登车设施生成 → 回收坡道 →
迎面列车递减里程 → 车道保底 → 清空登车区 → 更新速度。

`start_run(w)` 是开局：重置状态、预置第一组障碍与第一组登车设施。
"""

import random

from . import worldgen
from conf.config import (BOARDING_SPACING, DESPAWN_Z, SPAWN_Z, SPEED_BASE,
                     SPEED_MAX)


def start_run(w):
    """开一局新游戏。"""
    w.reset()
    w.state = "playing"
    # 开局先放一组障碍，别让玩家空跑太久
    worldgen.spawn_pattern(w, 76.0)
    w.next_spawn = SPAWN_Z + random.uniform(28.0, 36.0)
    worldgen.spawn_boarding(w, 108.0)
    worldgen.ensure_lane_open(w)
    # 关键：开局这组已经占用了 108~140 米，下一次生成必须推到那之后，
    # 否则推进第一帧又会生成一组并把这组后面的列车清掉。
    w.next_boarding = 108.0 + BOARDING_SPACING


def advance(w, dt):
    d = w.speed * dt
    w.travel += d
    w.dist += d

    # 障碍物存的是里程 s，屏幕 z 由 s - travel 现算，因此不需要逐帧搬家
    kill = w.travel + DESPAWN_Z
    if w.obstacles:
        # 迎面列车穿过玩家后从近端回收；普通障碍按远端回收
        w.obstacles = [o for o in w.obstacles
                       if o.s + o.sz * 0.5 > kill]
    if w.coin_list:
        w.coin_list = [c for c in w.coin_list if c.s > kill - 4.0]
    if w.pickups:
        w.pickups = [pk for pk in w.pickups if pk.s > kill]

    w.next_spawn -= d
    if w.next_spawn <= SPAWN_Z:
        worldgen.spawn_pattern(w, w.travel + SPAWN_Z)
        w.next_spawn = SPAWN_Z + random.uniform(25.0, 35.0)

    w.next_boarding -= d
    if w.next_boarding <= SPAWN_Z:
        worldgen.spawn_boarding(w, w.travel + SPAWN_Z)
        w.next_boarding = SPAWN_Z + BOARDING_SPACING + random.uniform(-25.0, 25.0)
    if w.ramps:
        w.ramps = [rp for rp in w.ramps if rp.s0 + rp.length > kill - 12.0]

    for ob in w.obstacles:
        if ob.moving:
            ob.s -= ob.move_speed * dt     # 迎面：里程递减
    worldgen.ensure_lane_open(w)

    # 迎面列车会从远处漂进登车区；这些车道必须一直保持空旷
    if w.ramps:
        keep = []
        for ob in w.obstacles:
            bad = False
            if ob.moving and not ob.walkable:
                for rp in w.ramps:
                    if (abs(ob.x - rp.x) < 0.4 and
                            ob.s + ob.sz * 0.5 > rp.s0 - 6.0 and
                            ob.s - ob.sz * 0.5 < rp.s0 + rp.length + 14.0):
                        bad = True
                        break
            if not bad:
                keep.append(ob)
        w.obstacles = keep

    w.speed = min(SPEED_MAX, SPEED_BASE + w.dist * 0.0105)
