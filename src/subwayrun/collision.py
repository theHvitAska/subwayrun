# -*- coding: utf-8 -*-
"""支撑面与碰撞判定。

- `surface_y()`：脚下相对跑道的高度（车顶 > 坡道 > 地面），是玩家贴地/起跳的基准。
- `check_collisions()`：三轴 AABB 判定，分发"撞车 / 滑板抵挡 / 吃金币 / 捡道具"。
- `die()`：撞车结算（清连击、破纪录、写存档、爆散粒子）。

本模块只读 `World` 的几何信息，唯一的写入口是上面列出的结果字段与对象表；
对外副作用（音效、存档）统一走 `Services`。
"""

from . import effects, powerups
from conf.config import COMBO_TIMEOUT, RAMP_HALF, TRAIN_ROOF
from .fonts import T
from .mathutil import clamp


def surface_y(w, s, x, current_y=0.0):
    """脚下相对跑道的高度：坡道 > 车厢地板 > 地面。"""
    y = 0.0
    for rp in w.ramps:
        if abs(x - rp.x) < RAMP_HALF + 0.20:
            # 最后 1 米是平台，保证进车前脚已经到车顶高度
            u = clamp((s - rp.s0) / (rp.length - 1.0), 0.0, 1.0)
            if 0.0 <= (s - rp.s0) <= rp.length:
                y = max(y, rp.height * u)
    for ob in w.obstacles:
        if (ob.walkable and abs(x - ob.x) < 0.90 and
                current_y >= TRAIN_ROOF - 0.15):
            near, far = ob.s - ob.sz * 0.5, ob.s + ob.sz * 0.5
            if near <= s <= far:
                y = max(y, ob.y0 + TRAIN_ROOF)
    return y


def check_collisions(w, svc, dt):
    p = w.player
    ps = w.travel
    # 玩家自身纵向有 0.9 的厚度，单帧位移远小于它，只需很小的扫掠余量
    sweep = min((w.speed + 10.0) * dt * 0.55, 0.6)
    px0, px1 = p.x - 0.40, p.x + 0.40
    py0, py1 = p.y, p.y + p.height
    pz0, pz1 = ps - 0.45 - sweep, ps + 0.45 + sweep

    flying = w.power["jetpack"] > 0.0
    for ob in w.obstacles:
        if abs(ob.s - ps) > ob.sz * 0.5 + 3.0:
            continue
        ox0, ox1 = ob.x - ob.sx * 0.5, ob.x + ob.sx * 0.5
        oy0, oy1 = ob.y0, ob.y0 + ob.sy
        oz0, oz1 = ob.s - ob.sz * 0.5, ob.s + ob.sz * 0.5
        if not (px1 > ox0 and px0 < ox1 and py1 > oy0 and py0 < oy1 and pz1 > oz0 and pz0 < oz1):
            continue
        if flying or w.invuln > 0.0:
            continue
        if (ob.walkable and abs(p.x - ob.x) < 0.9
                and p.y >= ob.y0 + TRAIN_ROOF - 0.12):
            continue
        if w.power["board"] > 0.0:
            w.power["board"] = 0.0
            w.invuln = 1.3
            ob.s = -1.0e6
            w.shake = 0.75
            w.flash = 0.5
            svc.play("board")
            w.toast = T("滑板挡下了一次撞击！", "Hoverboard saved you!")
            w.toast_t = 1.8
            effects.board_burst(w)
            continue
        die(w, svc, ob)
        return

    reach = 1.45 if flying else 0.68
    low = p.y - (2.8 if flying else 0.4)
    high = p.y + p.height + 0.6
    for c in w.coin_list:
        if ps - 1.2 < c.s < ps + 1.2 and abs(c.x - p.x) < reach and low < c.y < high:
            effects.burst(w, c.x, c.y, c.s - ps)
            c.s = -1.0e9
            w.coins += 1
            w.combo += 1
            w.combo_t = COMBO_TIMEOUT
            w.score = w.current_score
            w.flash = 0.30
            svc.play("coin")
    if w.coin_list:
        w.coin_list = [c for c in w.coin_list if c.s > -1.0e8]

    for pk in w.pickups:
        dz = pk.s - ps
        if -1.0 < dz < 1.4 and abs(pk.x - p.x) < 0.8 and low - 0.3 < pk.y < (p.y + 2.1):
            pk.s = -1.0e6
            powerups.apply(w, svc, pk.kind)
    if w.pickups:
        w.pickups = [pk for pk in w.pickups if pk.s > -1.0e8]


def die(w, svc, ob):
    """撞车结算。"""
    w.state = "dead"
    w.dead_t = 0.0
    w.shake = 1.0
    w.score = w.current_score
    w.combo = 0
    w.hint_t = 0.0
    if not w.tutorial_done:
        w.tutorial_done = True
        svc.save()
    svc.play("crash")
    w.new_record = w.score > w.best
    if w.new_record:
        w.best = w.score
        svc.save()
    effects.crash_burst(w)
