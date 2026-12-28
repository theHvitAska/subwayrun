# -*- coding: utf-8 -*-
"""玩法实体：障碍物、金币、道具、坡道、玩家。

这些类只持有自己的字段与最基础的自运动（玩家的换道/跳跃/翻滚），
不关心碰撞、计分、生成与绘制；因此可以脱离渲染单独测试。
"""

import math
import random

from conf.config import (GRAVITY, JET_Y, JUMP_V, LANE_SPEED, LANES, PLAYER_H,
                     RAMP_H, RAMP_LEN, ROLL_H, ROLL_TIME)
from .mathutil import clamp


class Obstacle:
    """障碍物用"跑道里程 s"定位：s 不随滚动改变，屏幕 z = s - travel，
    这样高度永远等于 track_y(s)，坡度怎么起伏都不会漂移。"""

    __slots__ = ("kind", "x", "y0", "s", "sx", "sy", "sz", "color",
                 "walkable", "moving", "move_speed")

    def __init__(self, kind, lane_x, y0, s, sx, sy, sz, color=(200, 80, 80)):
        self.kind = kind
        self.x = lane_x
        self.y0 = y0
        self.s = s
        self.sx = sx
        self.sy = sy
        self.sz = sz
        self.color = color
        self.walkable = False       # 是否允许玩家从坡道进入车厢
        self.moving = False         # 是否迎面行驶（里程递减）
        self.move_speed = 0.0


class Coin:
    """y 是"相对跑道表面"的高度。"""

    __slots__ = ("x", "y", "s", "spin")

    def __init__(self, x, y, s):
        self.x = x
        self.y = y
        self.s = s
        self.spin = random.uniform(0.0, 6.28)


class Pickup:
    """赛道上的道具：s 是里程，y 是相对路面的高度。"""

    __slots__ = ("kind", "x", "y", "s", "spin")

    def __init__(self, kind, lane_x, s, y=1.25):
        self.kind = kind
        self.x = lane_x
        self.y = y
        self.s = s
        self.spin = random.uniform(0.0, 6.28)


class Ramp:
    """从地面通向车厢入口的坡道，s0 是坡底里程。"""

    __slots__ = ("lane", "x", "s0", "length", "height")

    def __init__(self, lane, s0, length=RAMP_LEN, height=RAMP_H):
        self.lane = lane
        self.x = LANES[lane]
        self.s0 = s0
        self.length = length
        self.height = height


class Player:
    def __init__(self):
        self.reset()

    def reset(self):
        self.lane = 1
        self.x = 0.0
        self.y = 0.0
        self.vy = 0.0
        self.target_x = 0.0
        self.rolling = 0.0
        self.phase = 0.0
        self.tilt = 0.0
        self.just_landed = False
        self.flying = False
        self.ground = 0.0           # 脚下的支撑高度（相对跑道表面）

    @property
    def height(self):
        return ROLL_H if self.rolling > 0.0 else PLAYER_H

    def update(self, dt, speed, flying=False, ground=0.0):
        self.flying = flying
        self.ground = ground
        # 换道：指数平滑，帧率无关
        k = 1.0 - math.exp(-LANE_SPEED * dt)
        self.x += (self.target_x - self.x) * k
        self.tilt = clamp((self.target_x - self.x) * 0.32, -0.5, 0.5)

        # 喷气背包：悬浮在固定高度，不受重力影响
        if flying:
            self.y += (JET_Y - self.y) * (1.0 - math.exp(-7.0 * dt))
            self.vy = 0.0
            self.rolling = 0.0
            self.just_landed = False
        # 坡道/车厢地板：贴着支撑面走，起跳与落地都以它为基准
        elif self.y > ground + 0.001 or self.vy != 0.0 or ground > 0.0:
            self.vy -= GRAVITY * dt
            self.y += self.vy * dt
            self.just_landed = False
            if self.y <= ground:
                if self.vy < -6.0:
                    self.just_landed = True
                self.y = ground
                self.vy = 0.0
        else:
            self.y = ground

        if self.rolling > 0.0:
            self.rolling = max(0.0, self.rolling - dt)

        self.phase += dt * (5.0 + speed * 0.32)

    # --- 动作 ---
    def move(self, d):
        self.lane = int(clamp(self.lane + d, 0, 2))
        self.target_x = LANES[self.lane]

    def jump(self):
        if self.y <= self.ground + 0.02:
            self.vy = JUMP_V
            # 关键：从坡道或车顶起跳时必须相对于支撑面抬升，
            # 直接写 0.02 会让角色瞬移到地面并立刻撞进列车。
            self.y = self.ground + 0.02
            self.rolling = 0.0

    def roll(self):
        if self.y > 0.05:
            self.vy = min(self.vy, -JUMP_V * 1.4)   # 空中快速下坠
        self.rolling = ROLL_TIME
