# -*- coding: utf-8 -*-
"""相机：只负责位姿（位置 + right/up/fwd 三个基向量）与世界→相机空间变换。

不持有任何玩法状态；渲染器与粒子绘制共用同一个 `Camera` 实例。
"""

import math


class Camera:
    __slots__ = ("pos", "right", "up", "fwd")

    def __init__(self):
        self.pos = (0.0, 3.0, -8.0)
        self.right = (1.0, 0.0, 0.0)
        self.up = (0.0, 1.0, 0.0)
        self.fwd = (0.0, 0.0, 1.0)

    def look_at(self, pos, target, roll=0.0):
        self.pos = pos
        fx = target[0] - pos[0]
        fy = target[1] - pos[1]
        fz = target[2] - pos[2]
        d = math.sqrt(fx * fx + fy * fy + fz * fz) or 1.0
        fx, fy, fz = fx / d, fy / d, fz / d

        # right = normalize(cross(worldUp, fwd)) ，worldUp = (0,1,0)
        rx, ry, rz = fz, 0.0, -fx
        d = math.sqrt(rx * rx + rz * rz) or 1.0
        rx, rz = rx / d, rz / d

        # up = cross(fwd, right)
        ux = fy * rz - fz * ry
        uy = fz * rx - fx * rz
        uz = fx * ry - fy * rx

        if roll:
            cr, sr = math.cos(roll), math.sin(roll)
            rx, ux = rx * cr + ux * sr, ux * cr - rx * sr
            ry, uy = ry * cr + uy * sr, uy * cr - ry * sr
            rz, uz = rz * cr + uz * sr, uz * cr - rz * sr

        self.fwd = (fx, fy, fz)
        self.right = (rx, ry, rz)
        self.up = (ux, uy, uz)

    def to_cam(self, p):
        dx = p[0] - self.pos[0]
        dy = p[1] - self.pos[1]
        dz = p[2] - self.pos[2]
        r = self.right
        u = self.up
        f = self.fwd
        return (dx * r[0] + dy * r[1] + dz * r[2],
                dx * u[0] + dy * u[1] + dz * u[2],
                dx * f[0] + dy * f[1] + dz * f[2])
