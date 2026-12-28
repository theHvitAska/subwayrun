# -*- coding: utf-8 -*-
"""单帧模拟：把各玩法模块按固定顺序串起来。

`update()` 的执行顺序与单文件版本 `Game.update` 逐句一致：

    计时衰减 → 状态分支
      ├─ menu   ：菜单自动巡航
      ├─ paused ：只更新相机
      ├─ dead   ：结算计时 + 粒子 + 相机
      └─ playing：推进 → 道具计时 → 引导提示 → 玩家运动 → 车顶状态
                  → 磁铁 → 落地扬尘 → 碰撞 → 计分 → 粒子 → 相机

任何一步的顺序变化都会改变行为，重构时不要重排。
"""

import math
import random

from . import advance, collision, effects, powerups
from conf.config import CAM_BACK, CAM_HORIZ, CAM_PITCH
from .fonts import T
from .mathutil import clamp
from .terrain import track_slope, track_y


def update(w, cam, svc, dt):
    w.time += dt
    if w.flash > 0.0:
        w.flash = max(0.0, w.flash - dt * 3.0)
    if w.shake > 0.0:
        w.shake = max(0.0, w.shake - dt * 2.6)
    if w.toast_t > 0.0:
        w.toast_t = max(0.0, w.toast_t - dt)
    if w.hint_t > 0.0:
        w.hint_t = max(0.0, w.hint_t - dt)

    if w.state == "menu":
        w.speed = 11.0
        w.travel += w.speed * dt
        w.player.phase += dt * 9.0
        update_camera(w, cam, dt)
        return

    if w.state in ("paused", "dead"):
        if w.state == "dead":
            w.dead_t += dt
            effects.update_particles(w, dt)
        update_camera(w, cam, dt)
        return

    # --- playing ---
    advance.advance(w, dt)
    powerups.tick(w, dt)

    if not w.tutorial_done:
        tips = ((25.0, T("← → 换道，避开列车", "LEFT/RIGHT to dodge trains")),
                (55.0, T("↑ 跳过矮栏", "UP to jump over hurdles")),
                (95.0, T("↓ 翻滚钻过横杆", "DOWN to slide under bars")))
        if w.hint_stage < len(tips) and w.dist >= tips[w.hint_stage][0]:
            w.hint, w.hint_t = tips[w.hint_stage][1], 3.4
            w.hint_stage += 1

    flying = w.power["jetpack"] > 0.0
    ground = collision.surface_y(w, w.travel, w.player.x, w.player.y)
    w.player.update(dt, w.speed, flying, ground)
    w.on_train = ground > 0.01 and not flying and any(
        ob.walkable and abs(w.player.x - ob.x) < 0.9
        and ob.s - ob.sz * 0.5 <= w.travel <= ob.s + ob.sz * 0.5
        for ob in w.obstacles)
    powerups.magnet(w, dt)
    if w.player.just_landed:
        effects.landing_dust(w)
    collision.check_collisions(w, svc, dt)
    w.score = w.current_score
    effects.update_particles(w, dt)
    update_camera(w, cam, dt)


def update_camera(w, cam, dt):
    p = w.player
    tgt_x = p.x * 0.62
    k = 1.0 - math.exp(-9.0 * dt)
    w.cam_x += (tgt_x - w.cam_x) * k
    tgt_roll = -p.tilt * 0.10
    w.cam_roll += (tgt_roll - w.cam_roll) * k

    sx = sy = 0.0
    if w.shake > 0.0:
        a = w.shake * w.shake * 0.55
        sx = random.uniform(-a, a)
        sy = random.uniform(-a, a)

    # 相机站在玩家脚下的地形高度上；再用前方坡度前馈俯仰角，
    # 上坡时抬头、下坡时低头，坡道才不会糊住视野
    gy = track_y(w.travel)
    slope = track_slope(w.travel + 5.0)
    pitch = clamp(CAM_PITCH + math.atan(slope) * 1.15, -0.48, 0.36)

    w.cam_pitch = pitch
    cam_y = gy + 3.15 + p.y * 0.30
    cam.look_at(
        (w.cam_x + sx, cam_y + sy, CAM_BACK),
        (w.cam_x * 1.1, cam_y + math.tan(pitch) * CAM_HORIZ, CAM_BACK + CAM_HORIZ),
        w.cam_roll)
