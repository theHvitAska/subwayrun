# -*- coding: utf-8 -*-
"""软件 3D 渲染器：收集面片 → 排序 → 填充。

管线：世界坐标 → 相机空间 → 近平面裁剪 → 透视投影 → 背面剔除
      → 画家算法排序 → 双光源着色 + 距离雾 → `pygame.draw.polygon`

没有深度缓冲，因此**共面/重叠面片必须靠 `bias` 区分**，否则会闪烁。
本模块只做"把几何变成像素"，不认识任何玩法对象。
"""

import math

import pygame

from .camera import Camera
from conf.config import (FOCAL, FOG_COLOR, FOG_END, FOG_START, HEIGHT, LIGHT,
                     LIGHT2, NEAR, WIDTH)
from .mathutil import clip_near, mix

# 立方体 8 个顶点（相对中心），以及 6 个面的顶点索引 + 外法线
_BOX_LOCAL = ((-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1),
              (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1))
_BOX_FACES = (
    ((4, 5, 6, 7), (0, 0, 1)),     # 前
    ((1, 0, 3, 2), (0, 0, -1)),    # 后
    ((0, 4, 7, 3), (-1, 0, 0)),    # 左
    ((5, 1, 2, 6), (1, 0, 0)),     # 右
    ((3, 7, 6, 2), (0, 1, 0)),     # 上
    ((0, 1, 5, 4), (0, -1, 0)),    # 下
)


class Renderer:
    def __init__(self, surface):
        self.surf = surface
        self.cam = Camera()
        self.faces = []

    def begin(self):
        self.faces.clear()

    # ---- 核心：一个面片入队 ------------------------------------------------
    def push(self, cverts, normal, vis_pt, color, bias=0.0, lit=True, cull=True):
        # 背面剔除（地形面不参与：上坡路面高过视点时用 up 法线会被误判成背面）
        if normal is not None and cull:
            px, py, pz = self.cam.pos
            if ((vis_pt[0] - px) * normal[0] +
                    (vis_pt[1] - py) * normal[1] +
                    (vis_pt[2] - pz) * normal[2]) >= 0.0:
                return

        mx = mn = cverts[0][2]
        for c in cverts:
            z = c[2]
            if z > mx:
                mx = z
            elif z < mn:
                mn = z
        if mx < NEAR:
            return

        poly = cverts if mn >= NEAR else clip_near(cverts)
        if len(poly) < 3:
            return

        depth = 0.0
        for p in poly:
            depth += p[2]
        depth /= len(poly)
        if depth > FOG_END + 72.0:
            return

        pts = [(WIDTH * 0.5 + FOCAL * p[0] / p[2],
                HEIGHT * 0.5 - FOCAL * p[1] / p[2]) for p in poly]

        c = color
        if lit and normal is not None:
            lam = (normal[0] * LIGHT[0] + normal[1] * LIGHT[1] +
                   normal[2] * LIGHT[2])
            lam2 = (normal[0] * LIGHT2[0] + normal[1] * LIGHT2[1] +
                    normal[2] * LIGHT2[2])
            b = (0.58 + 0.34 * (lam if lam > 0.0 else 0.0) +
                 0.18 * (lam2 if lam2 > 0.0 else 0.0))
            c = (min(255, int(c[0] * b)),
                 min(255, int(c[1] * b)),
                 min(255, int(c[2] * b)))

        if depth > FOG_START:
            f = (depth - FOG_START) / (FOG_END - FOG_START)
            if f > 1.0:
                f = 1.0
            c = mix(c, FOG_COLOR, f * 0.96)

        self.faces.append((depth + bias, pts, c))

    # ---- 四边形（世界坐标） -----------------------------------------------
    def quad(self, pts, color, normal=None, bias=0.0, lit=True, cull=True):
        cv = [self.cam.to_cam(p) for p in pts]
        self.push(cv, normal, pts[0] if normal else None, color, bias, lit, cull)

    # ---- 立方体 ------------------------------------------------------------
    def box(self, cx, cy, cz, sx, sy, sz, color, bias=0.0, yaw=0.0, pitch=0.0):
        """pitch > 0 表示车头朝下（沿坡面贴合）。"""
        hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
        ca = math.cos(yaw) if yaw else 1.0
        sa = math.sin(yaw) if yaw else 0.0
        cp = math.cos(pitch) if pitch else 1.0
        sp = math.sin(pitch) if pitch else 0.0
        verts = []
        for ux, uy, uz in _BOX_LOCAL:
            lx, ly, lz = ux * hx, uy * hy, uz * hz
            if pitch:
                ly, lz = ly * cp - lz * sp, ly * sp + lz * cp
            verts.append((cx + lx * ca + lz * sa,
                          cy + ly,
                          cz - lx * sa + lz * ca))
        cv = [self.cam.to_cam(v) for v in verts]
        for idxs, nrm in _BOX_FACES:
            nx, ny, nz = nrm
            if pitch:
                ny, nz = ny * cp - nz * sp, ny * sp + nz * cp
            if yaw:
                nx, nz = nx * ca + nz * sa, -nx * sa + nz * ca
            face = (cv[idxs[0]], cv[idxs[1]], cv[idxs[2]], cv[idxs[3]])
            self.push(face, (nx, ny, nz), verts[idxs[0]], color, bias)

    # ---- 三角网格（导入的 OBJ 模型） ---------------------------------------
    def mesh(self, m, x, y, z, sx, sy, sz, yaw=0.0, pitch=0.0,
             base_color=None, bias=0.0):
        """把 Mesh 摆到 (x,y,z)，并按 (sx,sy,sz) 拉伸到目标包围盒。"""
        cy_, sy_ = math.cos(yaw), math.sin(yaw)
        cp, sp = math.cos(pitch), math.sin(pitch)
        wv = []
        cv = []
        for vx, vy, vz in m.verts:
            vx *= sx
            vy *= sy
            vz *= sz
            rx = vx * cy_ + vz * sy_          # yaw（绕 Y）
            rz = -vx * sy_ + vz * cy_
            ry = vy * cp - rz * sp            # pitch（绕 X）
            rz = vy * sp + rz * cp
            wx, wy, wz = x + rx, y + ry, z + rz
            wv.append((wx, wy, wz))
            cv.append(self.cam.to_cam((wx, wy, wz)))
        for (i0, i1, i2, ci), (nx, ny, nz) in zip(m.faces, m.normals):
            ny, nz = ny * cp - nz * sp, ny * sp + nz * cp
            nx, nz = nx * cy_ + nz * sy_, -nx * sy_ + nz * cy_
            col = base_color if (base_color is not None and not m.has_mtl) else m.colors[ci]
            self.push((cv[i0], cv[i1], cv[i2]), (nx, ny, nz), wv[i0], col, bias)

    # ---- 始终面向相机的多边形（圆盘 / 金币） -------------------------------
    def disc(self, x, y, z, rx, ry, color, sides=10, bias=0.0, spin=0.0):
        r = self.cam.right
        u = self.cam.up
        step = 6.283185307179586 / sides
        if sides % 2 == 0:
            step = 6.283185307179586 / sides
        pts = []
        for i in range(sides):
            a = i * step + spin
            ca = math.cos(a) * rx
            sa = math.sin(a) * ry
            pts.append((x + r[0] * ca + u[0] * sa,
                        y + r[1] * ca + u[1] * sa,
                        z + r[2] * ca + u[2] * sa))
        cv = [self.cam.to_cam(p) for p in pts]
        self.push(cv, None, None, color, bias, lit=False)

    # ---- 始终面向相机的广告牌 ---------------------------------------------
    def billboard(self, x, y, z, hw, hh, color, bias=0.0):
        r = self.cam.right
        u = self.cam.up
        pts = (
            (x - r[0] * hw - u[0] * hh, y - r[1] * hw - u[1] * hh, z - r[2] * hw - u[2] * hh),
            (x + r[0] * hw - u[0] * hh, y + r[1] * hw - u[1] * hh, z + r[2] * hw - u[2] * hh),
            (x + r[0] * hw + u[0] * hh, y + r[1] * hw + u[1] * hh, z + r[2] * hw + u[2] * hh),
            (x - r[0] * hw + u[0] * hh, y - r[1] * hw + u[1] * hh, z - r[2] * hw + u[2] * hh),
        )
        cv = [self.cam.to_cam(p) for p in pts]
        self.push(cv, None, None, color, bias, lit=False)

    def flush(self):
        self.faces.sort(key=lambda f: f[0], reverse=True)
        draw = pygame.draw.polygon
        surf = self.surf
        for _, pts, col in self.faces:
            draw(surf, col, pts, 0)
