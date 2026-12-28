# -*- coding: utf-8 -*-
"""道具系统：计时、磁铁吸附、拾取生效。

四种道具（`magnet` / `board` / `x2` / `jetpack`）共用一张 `World.power` 计时表，
计时归零即失效。滑板"抵一次撞击"的消耗逻辑在 `collision` 里（它属于判定）。
"""

from . import effects
from conf.config import MAGNET_RANGE, PICKUP_NAME, POWER_TIME
from .fonts import T
from .terrain import track_y


def tick(w, dt):
    """推进道具、无敌与连击计时。"""
    for k in w.power:
        if w.power[k] > 0.0:
            w.power[k] = max(0.0, w.power[k] - dt)
    if w.invuln > 0.0:
        w.invuln = max(0.0, w.invuln - dt)
    if w.combo_t > 0.0:
        w.combo_t = max(0.0, w.combo_t - dt)
        if w.combo_t <= 0.0 and w.combo > 0:
            w.combo = 0


def magnet(w, dt):
    """磁铁生效时把附近金币拉向玩家。"""
    if w.power["magnet"] <= 0.0:
        return
    k = min(1.0, dt * 5.5)
    for c in w.coin_list:
        dz = c.s - w.travel
        if 0.0 < dz < MAGNET_RANGE and abs(c.x - w.player.x) < 3.2:
            c.x += (w.player.x - c.x) * k
            c.y += (w.player.y + 0.9 - c.y) * k
            # 线圈把金币拉到身前一点点，而不是直接甩到身后导致收不到
            c.s += (w.travel + 0.55 - c.s) * min(1.0, dt * 3.2)


def apply(w, svc, kind):
    """拾取道具：重置计时、闪光、提示音、Toast 与火花。"""
    w.power[kind] = POWER_TIME[kind]
    w.flash = 0.6
    svc.play("power")
    cn, en = PICKUP_NAME[kind]
    w.toast = T("获得 " + cn, "GOT " + en)
    w.toast_t = 1.7
    effects.burst(w, w.player.x, track_y(w.travel) + 1.2, 0.0)
