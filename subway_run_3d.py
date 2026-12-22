#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
3D 地铁跑酷  (Subway Surfers 风格)
================================
纯 Python + Pygame 手写软件 3D 渲染，不依赖 OpenGL / 3D 引擎。

渲染管线：
    世界坐标 -> 相机空间(点积投影) -> 近平面裁剪(Sutherland-Hodgman)
             -> 透视投影 -> 背面剔除 -> 画家算法排序 -> 距离雾 -> 多边形填充

地形：
    跑道高度 = track_y(里程)，三组正弦叠加的连续起伏。
    障碍物存"里程 s"，屏幕 z = s - travel，高度 = track_y(s)，
    箱体按两端高度差加俯仰角，整体贴着坡面走。
    相机用前方坡度做俯仰前馈，上坡抬头、下坡低头。

操作：
    ← → / A D    左右换道
    ↑ / W / 空格 跳跃
    ↓ / S        翻滚（空中按 = 快速下坠）
    P            暂停
    R            重新开始
    M            开关音效
    F2           运行时导入 OBJ 模型
    ESC          退出

道具：磁铁吸币 / 滑板免撞一次 / 双倍得分 / 喷气背包
连击：每 8 枚金币提升一级倍率，最高 x6，与双倍道具相乘
坡道：沿坡道跑上车顶，车顶安全；对向列车只在三条车道上生成
"""

import json
import math
import os
import random
import sys

import pygame

# ---------------------------------------------------------------------------
# 基础常量
# ---------------------------------------------------------------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WIDTH, HEIGHT = 1280, 720
FPS = 60

NEAR = 0.25                       # 近裁剪面
FOV_Y = math.radians(62.0)        # 垂直视角
FOCAL = (HEIGHT * 0.5) / math.tan(FOV_Y * 0.5)

FOG_START, FOG_END = 28.0, 110.0  # 雾的起止距离
FOG_COLOR = (37, 50, 80)

SKY_TOP = (10, 13, 24)
SKY_BOT = (26, 32, 48)
HORIZON_GLOW = (58, 82, 132)

LIGHT = (-0.35, 0.85, -0.40)      # 主光：左上前方
_ln = math.sqrt(sum(c * c for c in LIGHT))
LIGHT = tuple(c / _ln for c in LIGHT)
LIGHT2 = (0.50, 0.20, 0.30)       # 补光：右侧，避免侧墙全黑
_ln2 = math.sqrt(sum(c * c for c in LIGHT2))
LIGHT2 = tuple(c / _ln2 for c in LIGHT2)

LANES = (-2.35, 0.0, 2.35)        # 三条跑道
TRACK_HALF = 4.55                 # 路面半宽
SPAWN_Z = 118.0                   # 障碍物生成位置（雾里）
DESPAWN_Z = -20.0

GRAVITY = 42.0
JUMP_V = 14.2
LANE_SPEED = 17.0                 # 换道插值速度
ROLL_TIME = 0.55

# 道具与连击
POWER_TIME = {"magnet": 7.0, "board": 9.0, "x2": 9.0, "jetpack": 6.0}
JET_Y = 3.15                       # 喷气背包巡航高度
COMBO_STEP = 8                     # 每 8 枚金币提升一级连击倍率
COMBO_MAX = 5                      # 连击倍率上限 x6（再乘双倍道具）
COMBO_TIMEOUT = 4.0                # 多久不吃币就断连

# 登车斜坡 / 可通行车厢 / 外侧行驶列车
RAMP_LEN = 16.0                    # 坡道沿里程的长度（通到车顶）
RAMP_H = 2.47                      # 车顶高度（2.5 的箱体贴坡后约 2.47）
RAMP_HALF = 0.82                   # 坡道半宽
TRAIN_ROOF = 2.47                  # 可通行列车的车顶高度
BOARDING_SPACING = 260.0           # 两组登车设施的间距
ONCOMING_SPEED = 17.0              # 迎面列车（主车道）的速度上限
PICKUP_CHANCE = 0.24               # 每组障碍附带道具的概率
MAGNET_RANGE = 17.0                # 磁铁吸附距离

SPEED_BASE, SPEED_MAX = 17.0, 37.0

# ---------------------------------------------------------------------------
# 地形：跑道沿里程 s 高低起伏（三组正弦叠加，坡度平缓、可无限延伸）
# ---------------------------------------------------------------------------
TRACK_WAVES = (
    (0.0260, 3.80, 0.00),   # 主起伏：波长约 240，振幅 3.8
    (0.0480, 0.80, 2.10),   # 小颠簸：让坡面不那么"规矩"
    (0.0095, 2.30, 4.40),   # 长趋势：大缓坡
)
T_W1, T_A1, T_P1 = TRACK_WAVES[0]
T_W2, T_A2, T_P2 = TRACK_WAVES[1]
T_W3, T_A3, T_P3 = TRACK_WAVES[2]

MAX_SLOPE = T_A1 * T_W1 + T_A2 * T_W2 + T_A3 * T_W3   # 最陡 ≈ 0.18（10°）
CAM_PITCH = -0.11        # 平地时的基准俯角
CAM_BACK = -8.2          # 相机在玩家身后的 z
CAM_HORIZ = 17.2         # 相机到注视点的水平距离
BG_PAD = 900             # 天空图上下额外预留的像素
BG_GLOW = BG_PAD // 2 + int(HEIGHT * 0.41)   # 光带在天空图内的 y


def track_y(s):
    """里程 s 处的跑道表面高度。"""
    return (T_A1 * math.sin(s * T_W1 + T_P1) +
            T_A2 * math.sin(s * T_W2 + T_P2) +
            T_A3 * math.sin(s * T_W3 + T_P3))


def track_slope(s, h=0.5):
    """里程 s 处的坡度 dy/ds（正 = 上坡）。"""
    return (track_y(s + h) - track_y(s - h)) / (2.0 * h)

PLAYER_H = 1.86                   # 站立碰撞高度
ROLL_H = 0.86                     # 翻滚碰撞高度

# 调色板
C_HOODIE = (54, 132, 232)
C_JEANS = (46, 58, 92)
C_SKIN = (246, 206, 168)
C_CAP = (228, 72, 72)
C_PACK = (246, 190, 62)
C_SHOE = (232, 232, 240)

GROUND_A = (49, 55, 71)
GROUND_B = (45, 51, 67)
C_LINE = (146, 162, 198)
WALL_A = (74, 82, 108)
WALL_B = (64, 71, 95)
C_NEON = ((86, 224, 240), (240, 112, 192))
ZONES = (
    ((74, 82, 108), (64, 71, 95)),    # 隧道段：冷蓝
    ((62, 86, 84), (52, 74, 72)),     # 检修段：偏绿
    ((92, 72, 88), (78, 62, 76)),     # 商业段：偏紫
)
AD_COLORS = ((196, 88, 72), (64, 132, 196), (222, 168, 70), (92, 168, 128))
C_GOLD = (255, 198, 60)
C_GOLD2 = (255, 232, 150)
PICKUP_COLOR = {
    "magnet": (244, 78, 92),
    "board": (86, 222, 232),
    "x2": (184, 116, 248),
    "jetpack": (255, 158, 68),
}
PICKUP_NAME = {
    "magnet": ("磁铁", "MAGNET"), "board": ("滑板", "BOARD"),
    "x2": ("双倍得分", "2X SCORE"), "jetpack": ("喷气背包", "JETPACK"),
}

TRAIN_COLORS = ((198, 66, 74), (58, 132, 198), (232, 148, 52), (86, 168, 128))


# ---------------------------------------------------------------------------
# 小工具
# ---------------------------------------------------------------------------
def clamp(v, a, b):
    return a if v < a else (b if v > b else v)


def mix(c1, c2, t):
    t = clamp(t, 0.0, 1.0)
    return (int(c1[0] + (c2[0] - c1[0]) * t),
            int(c1[1] + (c2[1] - c1[1]) * t),
            int(c1[2] + (c2[2] - c1[2]) * t))


def clip_near(poly):
    """把相机空间的凸多边形按 z >= NEAR 裁剪。"""
    out = []
    n = len(poly)
    prev = poly[-1]
    prev_in = prev[2] >= NEAR
    for i in range(n):
        cur = poly[i]
        cur_in = cur[2] >= NEAR
        if cur_in != prev_in:
            t = (NEAR - prev[2]) / (cur[2] - prev[2])
            out.append((prev[0] + (cur[0] - prev[0]) * t,
                        prev[1] + (cur[1] - prev[1]) * t,
                        NEAR))
        if cur_in:
            out.append(cur)
        prev = cur
        prev_in = cur_in
    return out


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


# ---------------------------------------------------------------------------
# 相机
# ---------------------------------------------------------------------------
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


# ---------------------------------------------------------------------------
# 渲染器：收集面片 -> 排序 -> 填充
# ---------------------------------------------------------------------------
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


# ---------------------------------------------------------------------------
# 自定义 3D 模型（OBJ）
#
# 约定：把 .obj 放进脚本旁边的 models/ 目录，文件名即"槽位"：
#     models/train.obj     替换列车
#     models/barrier.obj   替换矮栏
#     models/bar.obj       替换横杆
#     models/player.obj    替换玩家
# 模型的局部坐标会被自动归一化：水平居中、底面贴 y=0、整体塞进该槽位的包围盒，
# 所以任何尺寸/朝向的模型都能直接用。材质颜色读同名 .mtl 的 Kd。
# 面数超过上限会自动做顶点聚类简化。
# ---------------------------------------------------------------------------
MAX_MESH_TRIS = 340


class Mesh:
    __slots__ = ("name", "verts", "faces", "normals", "colors", "has_mtl", "tris")

    def __init__(self, name, verts, faces, colors, has_mtl):
        self.name = name
        self.verts = verts
        self.faces = faces
        self.colors = colors
        self.has_mtl = has_mtl
        self.tris = len(faces)
        self.normals = []
        for i0, i1, i2, _ in faces:
            a, b, c = verts[i0], verts[i1], verts[i2]
            ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
            vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
            nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
            ln = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
            self.normals.append((nx / ln, ny / ln, nz / ln))


def _load_mtl(path):
    """读 .mtl 里的漫反射色 Kd。"""
    colors = {}
    cur = None
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                p = line.split()
                if not p:
                    continue
                if p[0] == "newmtl" and len(p) > 1:
                    cur = p[1]
                    colors[cur] = (200, 202, 210)
                elif p[0] == "Kd" and cur and len(p) >= 4:
                    try:
                        colors[cur] = tuple(
                            max(0, min(255, int(round(float(v) * 255)))) for v in p[1:4])
                    except ValueError:
                        pass
    except OSError:
        pass
    return colors


def _cluster(verts, faces, res):
    """顶点聚类简化：把空间网格内的顶点合并，丢掉退化三角形。"""
    mn = [min(v[i] for v in verts) for i in range(3)]
    mx = [max(v[i] for v in verts) for i in range(3)]
    span = max(mx[0] - mn[0], mx[1] - mn[1], mx[2] - mn[2]) or 1.0
    cell = span / res
    index = {}
    acc = []
    sums = []
    remap = [0] * len(verts)
    for i, v in enumerate(verts):
        k = (int((v[0] - mn[0]) / cell), int((v[1] - mn[1]) / cell),
             int((v[2] - mn[2]) / cell))
        j = index.get(k)
        if j is None:
            j = len(sums)
            index[k] = j
            sums.append([0.0, 0.0, 0.0])
            acc.append(0)
        sv = sums[j]
        sv[0] += v[0]
        sv[1] += v[1]
        sv[2] += v[2]
        acc[j] += 1
        remap[i] = j
    new_verts = [(s[0] / n, s[1] / n, s[2] / n) for s, n in zip(sums, acc)]
    new_faces = []
    for i0, i1, i2, ci in faces:
        a, b, c = remap[i0], remap[i1], remap[i2]
        if a != b and b != c and a != c:
            new_faces.append((a, b, c, ci))
    return new_verts, new_faces


def load_obj(path, name=""):
    """解析 OBJ，返回归一化到单位包围盒的 Mesh（x/z 居中，底面 y=0）。"""
    verts = []
    faces = []
    colors = [(200, 202, 210)]
    color_index = {}
    mtl = {}
    cur = 0
    base = os.path.dirname(path)
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            p = line.split()
            if not p:
                continue
            tag = p[0]
            if tag == "v" and len(p) >= 4:
                try:
                    verts.append((float(p[1]), float(p[2]), float(p[3])))
                except ValueError:
                    pass
            elif tag == "f" and len(p) >= 4:
                idx = []
                for tok in p[1:]:
                    s0 = tok.split("/")[0]
                    if not s0:
                        continue
                    i = int(s0)
                    i = i - 1 if i > 0 else len(verts) + i
                    if 0 <= i < len(verts):
                        idx.append(i)
                for j in range(1, len(idx) - 1):
                    faces.append((idx[0], idx[j], idx[j + 1], cur))
            elif tag == "usemtl" and len(p) > 1:
                nm = p[1]
                if nm not in color_index:
                    color_index[nm] = len(colors)
                    colors.append(mtl.get(nm, (200, 202, 210)))
                cur = color_index[nm]
            elif tag == "mtllib" and len(p) > 1:
                mtl = _load_mtl(os.path.join(base, p[1]))
    if not verts or not faces:
        raise ValueError("没有可用的顶点/三角面")

    # 统一朝向：有向体积为负说明面是顺时针绕的，翻过来
    vol = 0.0
    for i0, i1, i2, _ in faces:
        a, b, c = verts[i0], verts[i1], verts[i2]
        vol += (a[0] * (b[1] * c[2] - b[2] * c[1])
                - a[1] * (b[0] * c[2] - b[2] * c[0])
                + a[2] * (b[0] * c[1] - b[1] * c[0]))
    if vol < 0:
        faces = [(i0, i2, i1, ci) for i0, i1, i2, ci in faces]

    # 面数超限就逐级简化
    if len(faces) > MAX_MESH_TRIS:
        for res in (56, 44, 34, 26, 20, 15, 11, 8, 6, 4, 3):
            verts, faces = _cluster(verts, faces, res)
            if len(faces) <= MAX_MESH_TRIS:
                break

    # 归一化到单位盒：x/z 居中到 [-0.5,0.5]，y 从 0 到 1
    mnx = min(v[0] for v in verts); mxx = max(v[0] for v in verts)
    mny = min(v[1] for v in verts); mxy = max(v[1] for v in verts)
    mnz = min(v[2] for v in verts); mxz = max(v[2] for v in verts)
    ex = (mxx - mnx) or 1.0
    ey = (mxy - mny) or 1.0
    ez = (mxz - mnz) or 1.0
    cx = (mnx + mxx) * 0.5
    cz = (mnz + mxz) * 0.5
    unit = [((v[0] - cx) / ex, (v[1] - mny) / ey, (v[2] - cz) / ez) for v in verts]
    return Mesh(name or os.path.basename(path), unit, faces, colors, bool(mtl))


def load_models(folder):
    """扫描 models/ 下与槽位同名的 .obj。返回 ({slot: Mesh}, 提示文本)。"""
    slots = ("train", "barrier", "bar", "player")
    got = {}
    notes = []
    for slot in slots:
        path = os.path.join(folder, slot + ".obj")
        if not os.path.exists(path):
            continue
        try:
            m = load_obj(path, slot)
            got[slot] = m
            notes.append("%s(%d面)" % (slot, m.tris))
        except Exception as e:
            notes.append("%s 失败:%s" % (slot, e))
    return got, notes


# ---------------------------------------------------------------------------
# 字体
# ---------------------------------------------------------------------------
# 直接按路径找中文字体：比 pygame.font.match_font 可靠得多。
# 有些 Windows 机器的字体注册表里存在非法项，match_font / SysFont 会直接抛
# TypeError: expected str, bytes or os.PathLike object, not int，导致游戏一启动就崩。
FONT_FILES = (
    r"C:/Windows/Fonts/msyh.ttc",
    r"C:/Windows/Fonts/msyhbd.ttc",
    r"C:/Windows/Fonts/msyhl.ttc",
    r"C:/Windows/Fonts/simhei.ttf",
    r"C:/Windows/Fonts/Deng.ttf",
    r"C:/Windows/Fonts/simsun.ttc",
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
)


def _find_cjk_font():
    for path in FONT_FILES:
        if os.path.exists(path):
            try:
                pygame.font.Font(path, 16)      # 能打开才算数
                return path
            except Exception:
                continue
    for name in ("microsoftyahei", "msyh", "simhei", "dengxian", "simsun",
                 "notosanscjksc", "pingfangsc", "heiti"):
        try:
            p = pygame.font.match_font(name)
        except Exception:
            p = None
        if p:
            return p
    return None


CJK_FONT = None
CN = False
_FONT_CACHE = {}


def get_font(size, bold=False):
    key = (size, bold)
    f = _FONT_CACHE.get(key)
    if f is None:
        f = None
        for path in (CJK_FONT, None):          # None = pygame 内置字体，永远可用
            try:
                f = pygame.font.Font(path, size)
                break
            except Exception:
                f = None
        if f is None:
            f = pygame.font.Font(None, size)
        try:
            f.set_bold(bold)
        except Exception:
            pass
        _FONT_CACHE[key] = f
    return f


def T(cn_text, en_text):
    return cn_text if CN else en_text


# ---------------------------------------------------------------------------
# 程序化音效：不引入任何外部音频文件；音频不可用时静默降级
# ---------------------------------------------------------------------------
class SoundBank:
    RATE = 22050

    def __init__(self, enabled=True):
        self.enabled = bool(enabled)
        self.ok = False
        self.sounds = {}
        try:
            if pygame.mixer.get_init() is None:
                pygame.mixer.init(frequency=self.RATE, size=-8, channels=1, buffer=256)
            self.ok = pygame.mixer.get_init() is not None
        except Exception:
            self.ok = False
        if self.ok:
            spec = {
                "coin": (880, 1320, 0.09, 0.0),
                "power": (420, 1180, 0.26, 0.0),
                "jump": (260, 480, 0.10, 0.0),
                "roll": (210, 110, 0.12, 0.0),
                "crash": (190, 45, 0.34, 0.75),
                "board": (640, 280, 0.18, 0.0),
            }
            for name, (f0, f1, dur, noise) in spec.items():
                try:
                    self.sounds[name] = pygame.mixer.Sound(buffer=self._wave(f0, f1, dur, noise))
                except Exception:
                    self.ok = False
                    break

    def _wave(self, f0, f1, dur, noise=0.0):
        n = int(self.RATE * dur)
        buf = bytearray(n)
        for i in range(n):
            u = i / max(1, n - 1)
            f = f0 + (f1 - f0) * u
            env = (1.0 - u) ** 1.4
            if noise:
                v = random.uniform(-1.0, 1.0) * noise * env
            else:
                v = math.sin(2.0 * math.pi * f * (i / self.RATE)) * env
            buf[i] = max(0, min(255, 128 + int(105 * v)))
        return bytes(buf)

    def play(self, name):
        if not (self.enabled and self.ok):
            return
        snd = self.sounds.get(name)
        if snd is not None:
            try:
                snd.play()
            except Exception:
                pass

    def toggle(self):
        self.enabled = not self.enabled
        return self.enabled


# ---------------------------------------------------------------------------
# 游戏对象
# ---------------------------------------------------------------------------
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


# ---------------------------------------------------------------------------
# 主游戏
# ---------------------------------------------------------------------------
class Game:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption("3D 地铁跑酷 · Python 复刻")
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        self.clock = pygame.time.Clock()

        global CJK_FONT, CN
        CJK_FONT = _find_cjk_font()
        CN = CJK_FONT is not None

        self.renderer = Renderer(self.screen)
        self.cam = self.renderer.cam
        self.bg = self._make_background()
        self.overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.overlay.fill((6, 9, 16, 205))
        self.pause_overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.pause_overlay.fill((6, 9, 16, 130))
        self.flash_surf = pygame.Surface((WIDTH, HEIGHT))
        self.flash_surf.fill((255, 226, 140))

        self.f_score = get_font(44, True)
        self.f_label = get_font(19)
        self.f_mid = get_font(28, True)
        self.f_big = get_font(74, True)
        self.f_small = get_font(22)

        self.models, model_notes = load_models(os.path.join(BASE_DIR, "models"))
        self.model_notes = model_notes
        for note in model_notes:
            print("[models]", note)

        self.best, self.sound_on, self.tutorial_done = self._load_save()
        self.sound = SoundBank(self.sound_on)
        self.player = Player()
        self.reset()
        self.running = True

    # ---------------- 数据持久化 ----------------
    def _best_path(self):
        return os.path.join(os.path.expanduser("~"), ".subway_run_3d.json")

    def _load_save(self):
        try:
            with open(self._best_path(), "r", encoding="utf-8") as f:
                d = json.load(f)
            return int(d.get("best", 0)), bool(d.get("sound", True)), bool(d.get("tutorial", False))
        except Exception:
            return 0, True, False

    def _load_best(self):
        return self._load_save()[0]

    def _save_best(self):
        try:
            with open(self._best_path(), "w", encoding="utf-8") as f:
                json.dump({"best": self.best, "sound": self.sound_on,
                           "tutorial": self.tutorial_done}, f)
        except Exception:
            pass

    # ---------------- 初始化 / 重开 ----------------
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

    def start(self):
        self.reset()
        self.state = "playing"
        # 开局先放一组障碍，别让玩家空跑太久
        self.spawn_pattern(76.0)
        self.next_spawn = SPAWN_Z + random.uniform(28.0, 36.0)
        self.spawn_boarding(108.0)
        self._ensure_lane_open()
        # 关键：开局这组已经占用了 108~140 米，下一次生成必须推到那之后，
        # 否则 scroll 第一帧又会生成一组并把这组后面的列车清掉。
        self.next_boarding = 108.0 + BOARDING_SPACING

    def surface_y(self, s, x, current_y=0.0):
        """脚下相对跑道的高度：坡道 > 车厢地板 > 地面。"""
        y = 0.0
        for rp in self.ramps:
            if abs(x - rp.x) < RAMP_HALF + 0.20:
                # 最后 1 米是平台，保证进车前脚已经到车顶高度
                u = clamp((s - rp.s0) / (rp.length - 1.0), 0.0, 1.0)
                if 0.0 <= (s - rp.s0) <= rp.length:
                    y = max(y, rp.height * u)
        for ob in self.obstacles:
            if (ob.walkable and abs(x - ob.x) < 0.90 and
                    current_y >= TRAIN_ROOF - 0.15):
                near, far = ob.s - ob.sz * 0.5, ob.s + ob.sz * 0.5
                if near <= s <= far:
                    y = max(y, ob.y0 + TRAIN_ROOF)
        return y

    def spawn_boarding(self, s):
        """在一段空出来的轨道上放坡道 + 可进入的车厢。"""
        lane = random.choice((0, 2))
        sz = random.uniform(8.0, 10.0)
        near = s + RAMP_LEN
        far = near + sz
        # 清空这一整段，保证另外两条车道始终可通行
        self.obstacles = [o for o in self.obstacles
                          if not (o.s + o.sz * 0.5 > s - 6.0 and o.s - o.sz * 0.5 < far + 6.0)]
        self.ramps = [rp for rp in self.ramps
                      if not (rp.s0 + rp.length > s - 6.0 and rp.s0 < far + 6.0)]
        car = Obstacle("train", LANES[lane], 0.0, near + sz * 0.5,
                       2.06, 2.5, sz, random.choice(TRAIN_COLORS))
        car.walkable = True
        self.obstacles.append(car)
        # 车顶贴坡后的实际高度：2.5 * cos(坡角)
        roof_h = 2.5 * math.cos(math.atan(track_slope(near)))
        self.ramps.append(Ramp(lane, s, RAMP_LEN, roof_h))
        for i in range(6):
            u = i / 5.0
            self.coin_list.append(Coin(LANES[lane], roof_h * u + 0.95, s + u * RAMP_LEN))
        for z in range(int(sz / 2.0)):
            self.coin_list.append(Coin(LANES[lane], TRAIN_ROOF + 0.95, near + 1.2 + z * 2.0))

    def _ensure_lane_open(self):
        """任何里程切片上都至少留一条没有列车的车道。

        矮栏和横杆可以跳/滚通过，所以不算封路；只有列车算不可通行。
        登车用的静止列车也算占用一条车道，但它所在的坡道是可走的。
        """
        trains = [o for o in self.obstacles if o.kind == "train"]
        if len(trains) < 3:
            return
        s = self.travel - 6.0
        while s <= self.travel + 140.0:
            covering = []
            blocked = set()
            for ob in trains:
                near, far = ob.s - ob.sz * 0.5, ob.s + ob.sz * 0.5
                if near <= s <= far:
                    for i, lx in enumerate(LANES):
                        if abs(ob.x - lx) < 0.4:
                            blocked.add(i)
                            covering.append((ob, i))
                            break
            if len(blocked) >= 3:
                # 优先删掉普通迎面列车中较远的一列，保留登车列车
                victim = min(covering, key=lambda t: (t[0].walkable, -t[0].s))[0]
                if victim in self.obstacles:
                    self.obstacles.remove(victim)
                trains = [o for o in trains if o is not victim]
            s += 3.0

    @property
    def multiplier(self):
        combo_mult = 1 + min(COMBO_MAX, self.combo // COMBO_STEP)
        return combo_mult * (2 if self.power.get("x2", 0.0) > 0.0 else 1)

    @property
    def current_score(self):
        m = self.multiplier
        return int(self.dist) * m + self.coins * 10 * m

    # ---------------- 关卡生成 ----------------
    def _free_lanes(self, s):
        busy = set()
        for ob in self.obstacles:
            if abs(ob.s - s) < 7.0:
                for i, lx in enumerate(LANES):
                    if abs(ob.x - lx) < 0.3:
                        busy.add(i)
        return [i for i in range(3) if i not in busy]

    def add_train(self, lane, s):
        car = Obstacle("train", LANES[lane], 0.12, s, 2.06, 2.5,
                       random.uniform(7.0, 10.5), random.choice(TRAIN_COLORS))
        # 车头在近端(-z)，因此迎面行驶 = 里程递减
        car.moving = True
        car.move_speed = random.uniform(2.0, min(3.5, ONCOMING_SPEED))
        self.obstacles.append(car)

    def add_barrier(self, lane, s):
        self.obstacles.append(Obstacle(
            "barrier", LANES[lane], 0.0, s, 2.0, 0.86, 0.55, (232, 140, 58)))

    def add_bar(self, lane, s):
        self.obstacles.append(Obstacle(
            "bar", LANES[lane], 1.55, s, 2.0, 1.05, 0.55, (84, 196, 232)))

    def coin_line(self, lane, s, n):
        for i in range(n):
            self.coin_list.append(Coin(LANES[lane], 1.05, s + i * 2.3))

    def coin_arc(self, lane, s, n):
        for i in range(n):
            u = i / max(1, n - 1)
            self.coin_list.append(
                Coin(LANES[lane], 1.0 + 1.15 * math.sin(math.pi * u), s + (i - n * 0.5) * 2.0))

    def spawn_pattern(self, s):
        r = random.random()
        lanes = (0, 1, 2)
        if r < 0.26:
            lane = random.choice(lanes)
            self.add_train(lane, s)
            self.coin_line(random.choice([l for l in lanes if l != lane]), s - 4.0, 5)
        elif r < 0.46:
            free = random.choice(lanes)
            for l in lanes:
                if l != free:
                    self.add_train(l, s + random.uniform(-1.5, 1.5))
            self.coin_line(free, s - 7.0, 9)
        elif r < 0.64:
            blocked = random.sample(lanes, 2)
            for l in blocked:
                self.add_barrier(l, s)
            self.coin_arc(random.choice(blocked), s, 7)
        elif r < 0.80:
            blocked = random.sample(lanes, random.choice((1, 2)))
            for l in blocked:
                self.add_bar(l, s)
            free = [l for l in lanes if l not in blocked]
            self.coin_line(random.choice(free), s - 2.0, 4)
        elif r < 0.92:
            for l in lanes:
                self.add_barrier(l, s)
            self.coin_arc(1, s, 9)
        else:
            self.coin_line(random.choice(lanes), s, 6)

        # 道具放在障碍前方 10 米的空道上，避免一捡起来就撞车
        if random.random() < PICKUP_CHANCE:
            for offset in (-10.0, 12.0, -16.0):
                free = self._free_lanes(s + offset)
                if free:
                    kind = random.choice(("magnet", "board", "x2", "jetpack"))
                    self.pickups.append(
                        Pickup(kind, LANES[random.choice(free)], s + offset))
                    break

    # ---------------- 世界推进 ----------------
    def scroll(self, dt):
        d = self.speed * dt
        self.travel += d
        self.dist += d

        # 障碍物存的是里程 s，屏幕 z 由 s - travel 现算，因此不需要逐帧搬家
        kill = self.travel + DESPAWN_Z
        if self.obstacles:
            # 迎面列车穿过玩家后从近端回收；普通障碍按远端回收
            self.obstacles = [o for o in self.obstacles
                              if o.s + o.sz * 0.5 > kill]
        if self.coin_list:
            self.coin_list = [c for c in self.coin_list if c.s > kill - 4.0]
        if self.pickups:
            self.pickups = [pk for pk in self.pickups if pk.s > kill]

        self.next_spawn -= d
        if self.next_spawn <= SPAWN_Z:
            self.spawn_pattern(self.travel + SPAWN_Z)
            self.next_spawn = SPAWN_Z + random.uniform(25.0, 35.0)

        self.next_boarding -= d
        if self.next_boarding <= SPAWN_Z:
            self.spawn_boarding(self.travel + SPAWN_Z)
            self.next_boarding = SPAWN_Z + BOARDING_SPACING + random.uniform(-25.0, 25.0)
        if self.ramps:
            self.ramps = [rp for rp in self.ramps if rp.s0 + rp.length > kill - 12.0]

        for ob in self.obstacles:
            if ob.moving:
                ob.s -= ob.move_speed * dt     # 迎面：里程递减
        self._ensure_lane_open()

        # 迎面列车会从远处漂进登车区；这些车道必须一直保持空旷
        if self.ramps:
            keep = []
            for ob in self.obstacles:
                bad = False
                if ob.moving and not ob.walkable:
                    for rp in self.ramps:
                        if (abs(ob.x - rp.x) < 0.4 and
                                ob.s + ob.sz * 0.5 > rp.s0 - 6.0 and
                                ob.s - ob.sz * 0.5 < rp.s0 + rp.length + 14.0):
                            bad = True
                            break
                if not bad:
                    keep.append(ob)
            self.obstacles = keep

        self.speed = min(SPEED_MAX, SPEED_BASE + self.dist * 0.0105)

    def update(self, dt):
        self.time += dt
        if self.flash > 0.0:
            self.flash = max(0.0, self.flash - dt * 3.0)
        if self.shake > 0.0:
            self.shake = max(0.0, self.shake - dt * 2.6)
        if self.toast_t > 0.0:
            self.toast_t = max(0.0, self.toast_t - dt)
        if self.hint_t > 0.0:
            self.hint_t = max(0.0, self.hint_t - dt)

        if self.state == "menu":
            self.speed = 11.0
            self.travel += self.speed * dt
            self.player.phase += dt * 9.0
            self._update_camera(dt)
            return

        if self.state in ("paused", "dead"):
            if self.state == "dead":
                self.dead_t += dt
                self._update_particles(dt)
            self._update_camera(dt)
            return

        # --- playing ---
        self.scroll(dt)

        for k in self.power:
            if self.power[k] > 0.0:
                self.power[k] = max(0.0, self.power[k] - dt)
        if self.invuln > 0.0:
            self.invuln = max(0.0, self.invuln - dt)
        if self.combo_t > 0.0:
            self.combo_t = max(0.0, self.combo_t - dt)
            if self.combo_t <= 0.0 and self.combo > 0:
                self.combo = 0

        if not self.tutorial_done:
            tips = ((25.0, T("← → 换道，避开列车", "LEFT/RIGHT to dodge trains")),
                    (55.0, T("↑ 跳过矮栏", "UP to jump over hurdles")),
                    (95.0, T("↓ 翻滚钻过横杆", "DOWN to slide under bars")))
            if self.hint_stage < len(tips) and self.dist >= tips[self.hint_stage][0]:
                self.hint, self.hint_t = tips[self.hint_stage][1], 3.4
                self.hint_stage += 1

        flying = self.power["jetpack"] > 0.0
        ground = self.surface_y(self.travel, self.player.x, self.player.y)
        self.player.update(dt, self.speed, flying, ground)
        self.on_train = ground > 0.01 and not flying and any(
            ob.walkable and abs(self.player.x - ob.x) < 0.9
            and ob.s - ob.sz * 0.5 <= self.travel <= ob.s + ob.sz * 0.5
            for ob in self.obstacles)
        if self.power["magnet"] > 0.0:
            k = min(1.0, dt * 5.5)
            for c in self.coin_list:
                dz = c.s - self.travel
                if 0.0 < dz < MAGNET_RANGE and abs(c.x - self.player.x) < 3.2:
                    c.x += (self.player.x - c.x) * k
                    c.y += (self.player.y + 0.9 - c.y) * k
                    # 线圈把金币拉到身前一点点，而不是直接甩到身后导致收不到
                    c.s += (self.travel + 0.55 - c.s) * min(1.0, dt * 3.2)
        if self.player.just_landed:
            for _ in range(7):
                self.particles.append([
                    self.player.x + random.uniform(-0.35, 0.35),
                    self.player.y + random.uniform(0.05, 0.25),
                    random.uniform(-0.35, 0.35),
                    random.uniform(-2.6, 2.6), random.uniform(0.6, 2.6), random.uniform(-1.2, 1.2),
                    random.uniform(0.22, 0.42), (150, 168, 200),
                ])
        self._check_collisions(dt)
        self.score = self.current_score
        self._update_particles(dt)
        self._update_camera(dt)

    def _update_camera(self, dt):
        p = self.player
        tgt_x = p.x * 0.62
        k = 1.0 - math.exp(-9.0 * dt)
        self.cam_x += (tgt_x - self.cam_x) * k
        tgt_roll = -p.tilt * 0.10
        self.cam_roll += (tgt_roll - self.cam_roll) * k

        sx = sy = 0.0
        if self.shake > 0.0:
            a = self.shake * self.shake * 0.55
            sx = random.uniform(-a, a)
            sy = random.uniform(-a, a)

        # 相机站在玩家脚下的地形高度上；再用前方坡度前馈俯仰角，
        # 上坡时抬头、下坡时低头，坡道才不会糊住视野
        gy = track_y(self.travel)
        slope = track_slope(self.travel + 5.0)
        pitch = clamp(CAM_PITCH + math.atan(slope) * 1.15, -0.48, 0.36)

        self.cam_pitch = pitch
        cam_y = gy + 3.15 + p.y * 0.30
        self.cam.look_at(
            (self.cam_x + sx, cam_y + sy, CAM_BACK),
            (self.cam_x * 1.1, cam_y + math.tan(pitch) * CAM_HORIZ, CAM_BACK + CAM_HORIZ),
            self.cam_roll)

    # ---------------- 碰撞 ----------------
    def _check_collisions(self, dt):
        p = self.player
        ps = self.travel
        # 玩家自身纵向有 0.9 的厚度，单帧位移远小于它，只需很小的扫掠余量
        sweep = min((self.speed + 10.0) * dt * 0.55, 0.6)
        px0, px1 = p.x - 0.40, p.x + 0.40
        py0, py1 = p.y, p.y + p.height
        pz0, pz1 = ps - 0.45 - sweep, ps + 0.45 + sweep

        flying = self.power["jetpack"] > 0.0
        for ob in self.obstacles:
            if abs(ob.s - ps) > ob.sz * 0.5 + 3.0:
                continue
            ox0, ox1 = ob.x - ob.sx * 0.5, ob.x + ob.sx * 0.5
            oy0, oy1 = ob.y0, ob.y0 + ob.sy
            oz0, oz1 = ob.s - ob.sz * 0.5, ob.s + ob.sz * 0.5
            if not (px1 > ox0 and px0 < ox1 and py1 > oy0 and py0 < oy1 and pz1 > oz0 and pz0 < oz1):
                continue
            if flying or self.invuln > 0.0:
                continue
            if (ob.walkable and abs(p.x - ob.x) < 0.9
                    and p.y >= ob.y0 + TRAIN_ROOF - 0.12):
                continue
            if self.power["board"] > 0.0:
                self.power["board"] = 0.0
                self.invuln = 1.3
                ob.s = -1.0e6
                self.shake = 0.75
                self.flash = 0.5
                self.sound.play("board")
                self.toast = T("滑板挡下了一次撞击！", "Hoverboard saved you!")
                self.toast_t = 1.8
                for _ in range(18):
                    self.particles.append([
                        p.x + random.uniform(-0.5, 0.5), p.y + random.uniform(0.1, 0.9), -0.2,
                        random.uniform(-4, 4), random.uniform(1, 6), random.uniform(-2, 2),
                        random.uniform(0.25, 0.6), (110, 232, 240),
                    ])
                continue
            self._die(ob)
            return

        reach = 1.45 if flying else 0.68
        low = p.y - (2.8 if flying else 0.4)
        high = p.y + p.height + 0.6
        for c in self.coin_list:
            if ps - 1.2 < c.s < ps + 1.2 and abs(c.x - p.x) < reach and low < c.y < high:
                self._burst(c.x, c.y, c.s - ps)
                c.s = -1.0e9
                self.coins += 1
                self.combo += 1
                self.combo_t = COMBO_TIMEOUT
                self.score = self.current_score
                self.flash = 0.30
                self.sound.play("coin")
        if self.coin_list:
            self.coin_list = [c for c in self.coin_list if c.s > -1.0e8]

        for pk in self.pickups:
            dz = pk.s - ps
            if -1.0 < dz < 1.4 and abs(pk.x - p.x) < 0.8 and low - 0.3 < pk.y < (p.y + 2.1):
                pk.s = -1.0e6
                self._apply_power(pk.kind)
        if self.pickups:
            self.pickups = [pk for pk in self.pickups if pk.s > -1.0e8]

    def _apply_power(self, kind):
        self.power[kind] = POWER_TIME[kind]
        self.flash = 0.6
        self.sound.play("power")
        cn, en = PICKUP_NAME[kind]
        self.toast = T("获得 " + cn, "GOT " + en)
        self.toast_t = 1.7
        self._burst(self.player.x, track_y(self.travel) + 1.2, 0.0)

    def _die(self, ob):
        self.state = "dead"
        self.dead_t = 0.0
        self.shake = 1.0
        self.score = self.current_score
        self.combo = 0
        self.hint_t = 0.0
        if not self.tutorial_done:
            self.tutorial_done = True
            self._save_best()
        self.sound.play("crash")
        self.new_record = self.score > self.best
        if self.new_record:
            self.best = self.score
            self._save_best()
        p = self.player
        for _ in range(26):
            self.particles.append([
                p.x + random.uniform(-0.4, 0.4),
                p.y + random.uniform(0.2, 1.6),
                random.uniform(-0.4, 0.4),
                random.uniform(-3, 3), random.uniform(2, 9), random.uniform(-3, 3),
                random.uniform(0.5, 1.1), random.choice((200, 240, 255)),
            ])

    def _burst(self, x, y, z):
        for _ in range(9):
            self.particles.append([
                x, y, z,
                random.uniform(-2.4, 2.4), random.uniform(1.0, 5.0), random.uniform(-2.4, 2.4),
                random.uniform(0.25, 0.5), 1,
            ])

    def _update_particles(self, dt):
        alive = []
        for pt in self.particles:
            pt[6] -= dt
            if pt[6] <= 0:
                continue
            pt[3] *= 0.96
            pt[5] *= 0.96
            pt[4] -= 14.0 * dt
            pt[0] += pt[3] * dt
            pt[1] += pt[4] * dt
            pt[2] += pt[5] * dt - (self.speed * dt if self.state == "playing" else 0.0)
            alive.append(pt)
        self.particles = alive

    # ---------------- 绘制 ----------------
    def _make_background(self):
        """天空画成一张比屏幕高一截的长图，绘制时按相机俯仰整体位移，
        这样地平线光带永远贴着真正的地平线（上下坡时才不会出现硬接缝）。"""
        bh = HEIGHT + BG_PAD
        surf = pygame.Surface((WIDTH, bh))
        for y in range(bh):
            u = (y - BG_GLOW) / HEIGHT + 0.41
            t = clamp(u, 0.0, 1.0) ** 1.5
            c = mix(SKY_TOP, SKY_BOT, t)
            g = max(0.0, 1.0 - abs(y - BG_GLOW) / 150.0) ** 2
            if g > 0.0:
                c = mix(c, HORIZON_GLOW, g * 0.42)
            pygame.draw.line(surf, c, (0, y), (WIDTH, y))
        # 星点
        rnd = random.Random(2024)
        for _ in range(150):
            x = rnd.randrange(WIDTH)
            y = int(rnd.uniform(BG_GLOW - 430, BG_GLOW - 30))
            if 0 <= y < bh:
                b = rnd.randint(40, 120)
                surf.set_at((x, y), (b, b + 12, b + 30))
        return surf

    def draw(self):
        screen = self.screen
        # 天空随相机俯仰上下滑动，让光带始终落在地平线上
        bg_y = int(HEIGHT * 0.5 + FOCAL * math.tan(self.cam_pitch)) - BG_GLOW
        screen.blit(self.bg, (0, bg_y))

        r = self.renderer
        r.begin()
        self._draw_ground(r)
        self._draw_walls(r)
        self._draw_ramps(r)
        self._draw_coins(r)
        self._draw_pickups(r)
        self._draw_obstacles(r)
        self._draw_shadow(r)
        self._draw_power_visuals(r)
        self._draw_player(r)
        r.flush()

        self._draw_particles()
        if self.flash > 0.0:
            self._draw_flash()
        self._draw_hud()

    # --- 地形辅助：让平面贴合起伏的跑道 ---
    def _gquad(self, x0, x1, z0, z1, lift=0.0):
        y0 = track_y(self.travel + z0) + lift
        y1 = track_y(self.travel + z1) + lift
        return ((x0, y0, z0), (x1, y0, z0), (x1, y1, z1), (x0, y1, z1))

    def _wquad(self, x, yb, yt, z0, z1):
        y0 = track_y(self.travel + z0)
        y1 = track_y(self.travel + z1)
        return ((x, y0 + yb, z0), (x, y1 + yb, z1),
                (x, y1 + yt, z1), (x, y0 + yt, z0))

    # --- 登车坡道 ---
    def _draw_ramps(self, r):
        tz = self.travel
        for rp in self.ramps:
            z0 = rp.s0 - tz
            if z0 + rp.length < -12.0 or z0 > 130.0:
                continue
            n = 8
            x0, x1 = rp.x - RAMP_HALF, rp.x + RAMP_HALF
            run = rp.length - 1.0
            for i in range(n):
                a0 = i * run / n
                a1 = rp.length if i == n - 1 else (i + 1) * run / n
                u0, u1 = a0 / run, min(1.0, a1 / run)
                za, zb = z0 + a0, z0 + a1
                ga = track_y(rp.s0 + a0)
                gb = track_y(rp.s0 + a1)
                ya, yb = ga + rp.height * u0, gb + rp.height * u1
                # 顶面：整块实心铺满，交替色带表示方向
                col = (118, 136, 170) if i % 2 == 0 else (104, 122, 156)
                r.quad(((x0, ya, za), (x1, ya, za), (x1, yb, zb), (x0, yb, zb)),
                       col, (0.0, 1.0, 0.0), bias=1.60, lit=False, cull=False)
                # 两侧立面：从地面填到坡面，坡道才有厚度而不是几根线
                for sx, nx in ((x0, -1.0), (x1, 1.0)):
                    r.quad(((sx, ga + 0.01, za), (sx, gb + 0.01, zb),
                            (sx, yb, zb), (sx, ya, za)),
                           (62, 74, 102), (nx, 0.0, 0.0), bias=1.58,
                           lit=False, cull=False)
                # 近端亮边只在近处画，远处不足一像素
                if za < 42.0:
                    for sx in (x0 + 0.05, x1 - 0.05):
                        r.quad(((sx - 0.05, ya + 0.03, za), (sx + 0.05, ya + 0.03, za),
                                (sx + 0.05, yb + 0.03, zb), (sx - 0.05, yb + 0.03, zb)),
                               (188, 208, 236), (0.0, 1.0, 0.0), bias=1.55,
                               lit=False, cull=False)
            # 坡顶的入口标线
            y = track_y(rp.s0 + rp.length) + rp.height
            z = z0 + rp.length
            r.quad(((rp.x - RAMP_HALF, y + 0.03, z - 0.35),
                    (rp.x + RAMP_HALF, y + 0.03, z - 0.35),
                    (rp.x + RAMP_HALF, y + 0.03, z + 0.12),
                    (rp.x - RAMP_HALF, y + 0.03, z + 0.12)),
                   (250, 214, 120), (0.0, 1.0, 0.0), bias=1.50,
                   lit=False, cull=False)

    # --- 地面 ---
    def _draw_ground(self, r):
        seg = 2.0
        off = self.travel % seg
        idx0 = int(self.travel / seg)
        z = -14.0 - off
        for i in range(58):          # 近处 2 米一格，保证坡面细腻
            zz = z + i * seg
            if zz > 100.0:
                break
            c = GROUND_A if (i + idx0) % 2 == 0 else GROUND_B
            r.quad(self._gquad(-5.15, 5.15, zz, zz + seg), c,
                   (0.0, 1.0, 0.0), bias=2.0, cull=False)
        # 远处已经完全被雾吃掉，用 8 米一格，省掉一大半四边形
        seg = 8.0
        far = max(z + 58 * 2.0, 100.0)
        off2 = (self.travel + far) % seg
        zz = far - off2
        for i in range(14):
            if zz > 180.0:
                break
            r.quad(self._gquad(-5.15, 5.15, zz, zz + seg), GROUND_A,
                   (0.0, 1.0, 0.0), bias=2.0, cull=False)
            zz += seg

        # 车道虚线
        seg = 5.2
        off = self.travel % seg
        z = -14.0 - off
        for side in (-1, 1):
            x = side * 1.175
            for i in range(34):
                zz = z + i * seg
                if zz > 100.0:
                    break
                r.quad(self._gquad(x - 0.07, x + 0.07, zz, zz + 2.6, 0.02),
                       C_LINE, (0.0, 1.0, 0.0), bias=1.3, lit=False, cull=False)

        # 跑道外缘亮带（分成小段，保证画家算法排序正确）
        seg = 6.0
        off = self.travel % seg
        z = -14.0 - off
        for side in (-1, 1):
            x = side * (TRACK_HALF - 0.16)
            for i in range(30):
                zz = z + i * seg
                if zz > 100.0:
                    break
                r.quad(self._gquad(x - 0.10, x + 0.10, zz, zz + seg - 0.4, 0.03),
                       (70, 90, 126), (0.0, 1.0, 0.0), bias=1.25, lit=False, cull=False)

    # --- 两侧墙体 ---
    def _draw_walls(self, r):
        seg = 6.0
        off = self.travel % seg
        idx0 = int(self.travel / seg)
        zbase = -14.0 - off
        for side in (-1, 1):
            x = side * (TRACK_HALF + 0.35)
            nx = -side
            for i in range(30):
                z = zbase + i * seg
                if z > 168.0:
                    break
                alt = (i + idx0) % 2 == 0
                zone = int((self.travel + z) / 260.0) % len(ZONES)
                c = ZONES[zone][0 if alt else 1]
                # 每 9 格换一整块广告墙板：平铺替换而不是贴片，避免共面闪烁
                is_ad = z < 72.0 and (i + idx0) % 9 == 0
                if is_ad:
                    c = AD_COLORS[(i + idx0) // 9 % len(AD_COLORS)]
                if z < 72.0:
                    # 近处墙面分上下两段，靠色阶做出光照层次（两块互不重叠）
                    upper = c if is_ad else mix(c, (196, 212, 240), 0.10)
                    r.quad(self._wquad(x, 0.45, 2.05, z, z + seg),
                           c, (nx, 0.0, 0.0), bias=0.6)
                    r.quad(self._wquad(x, 2.05, 3.6, z, z + seg),
                           upper, (nx, 0.0, 0.0), bias=0.6)
                else:
                    r.quad(self._wquad(x, 0.45, 3.6, z, z + seg),
                           c, (nx, 0.0, 0.0), bias=0.6)
                if z > 72.0:      # 远处只保留主墙面，细节已不足一像素
                    continue
                # 踢脚
                r.quad(self._wquad(x, 0.0, 0.45, z, z + seg),
                       (54, 60, 80), (nx, 0.0, 0.0), bias=0.62)
                # 分缝
                r.quad(self._wquad(x - side * 0.01, 0.45, 3.6, z, z + 0.16),
                       (50, 56, 74), (nx, 0.0, 0.0), bias=0.58)
                # 顶部灯槽
                r.quad(self._wquad(x - side * 0.03, 3.30, 3.52, z + 0.35, z + seg - 0.35),
                       (118, 110, 88) if alt else (96, 90, 74),
                       (nx, 0.0, 0.0), bias=0.55, lit=False)
                # 霓虹灯条
                if (i + idx0) % 3 == 0:
                    nc = C_NEON[(i + idx0) // 3 % 2]
                    r.quad(self._wquad(x - side * 0.03, 2.56, 2.68, z + 0.9, z + seg - 1.4),
                           nc, (nx, 0.0, 0.0), bias=0.55, lit=False)

    # --- 列车：整节车厢是一组互不重叠的平铺面片 ---
    def _draw_train(self, r, ob, base, z, pitch):
        """早先用 8 个箱子叠出车厢，箱子的内部面会互相穿出来（腰线顶面糊在车身上）。
        现在把车壳拆成"色带平铺"的四边形：所有面共面但互不重叠，画家算法怎么排都正确。"""
        hx = ob.sx * 0.5
        hz = ob.sz * 0.5
        y0 = ob.y0
        y1 = ob.y0 + ob.sy
        col = ob.color
        dark = (int(col[0] * 0.70), int(col[1] * 0.70), int(col[2] * 0.70))
        win = (30, 42, 66)
        white = (236, 238, 244)
        roof = (226, 232, 240)
        lamp = (26, 30, 44)

        cp, sp = math.cos(pitch), math.sin(pitch)

        def P(lx, ly, lz):
            return (ob.x + lx, base + ly * cp - lz * sp, z + ly * sp + lz * cp)

        nx, nxf = (1.0, 0.0, 0.0), (-1.0, 0.0, 0.0)
        nf = (0.0, sp, -cp)
        nb = (0.0, -sp, cp)
        nt = (0.0, cp, sp)
        nbt = (0.0, -cp, -sp)

        def band(y_a, y_b, z_a, z_b, c):
            if y_b - y_a < 1e-4 or z_b - z_a < 1e-4:
                return
            r.quad((P(hx, y_a, z_a), P(hx, y_a, z_b), P(hx, y_b, z_b), P(hx, y_b, z_a)), c, nx)
            r.quad((P(-hx, y_a, z_a), P(-hx, y_a, z_b), P(-hx, y_b, z_b), P(-hx, y_b, z_a)), c, nxf)

        # 侧面竖直色带（车窗带 1.62~2.24 单独铺）
        for a, b, c in ((y0, 0.50, dark), (0.50, 1.22, col), (1.22, 1.34, white),
                        (1.34, 1.62, col), (2.24, y1, col)):
            band(a, b, -hz, hz, c)

        # 车窗带：窗与窗柱沿 z 交替平铺
        wa, wb = -hz + 0.16, hz - 0.16
        band(1.62, 2.24, -hz, wa, col)
        band(1.62, 2.24, wb, hz, col)
        n = max(2, int((ob.sz - 1.0) / 2.4))
        seg = max(0.6, (wb - wa) / n)
        for i in range(n):
            a = wa + i * seg
            b = min(a + seg, wb)
            pw = min(0.15, (b - a) * 0.24)
            for za, zb, c in ((a, a + pw, col), (a + pw, b - pw, win), (b - pw, b, col)):
                band(1.62, 2.24, za, zb, c)

        # 前后端面：按色带平铺，车头带灯罩
        def face(zc, ny, tiles):
            for xa, xb, ya, yb, c in tiles:
                r.quad((P(xa, ya, zc), P(xb, ya, zc), P(xb, yb, zc), P(xa, yb, zc)), c, ny)

        common = ((-hx, hx, y0, 0.50, dark), (-hx, hx, 0.50, 0.72, col),
                  (-hx, hx, 1.20, 1.34, white), (-hx, hx, 1.34, 1.62, col),
                  (-hx, hx, 1.62, 2.24, win), (-hx, hx, 2.24, y1, col))
        face(-hz, nf, common + (
            (-hx, -0.74, 0.72, 1.20, lamp), (-0.74, -0.40, 0.72, 1.20, (255, 238, 176)),
            (-0.40, 0.40, 0.72, 1.20, lamp), (0.40, 0.74, 0.72, 1.20, (255, 238, 176)),
            (0.74, hx, 0.72, 1.20, lamp)))
        face(hz, nb, common + ((-hx, hx, 0.72, 1.20, lamp),))

        # 车顶 / 车底
        r.quad((P(-hx, y1, -hz), P(hx, y1, -hz), P(hx, y1, hz), P(-hx, y1, hz)), roof, nt)
        r.quad((P(-hx, y0, -hz), P(hx, y0, -hz), P(hx, y0, hz), P(-hx, y0, hz)), (24, 28, 40), nbt)

    # --- 坡面间隙修正 ---
    def _train_lift(self, s, hz, y0):
        """直线车厢贴在弯曲坡面上时，弦与地面之间可能有几厘米穿插。
        沿车身采样，返回让最低点离地至少 2 厘米所需的最小抬升。"""
        h = hz * 2.0
        yn, yf = track_y(s - hz), track_y(s + hz)
        base = (yn + yf) * 0.5
        pitch = math.atan2(yn - yf, h)
        cp, sp = math.cos(pitch), math.sin(pitch)
        need = 0.0
        for i in range(9):
            lz = -hz + h * i / 8.0
            body = base + y0 * cp - lz * sp
            need = max(need, track_y(s + lz) - body)
        return max(0.0, need) + 0.02

    # --- 障碍物 ---
    def _draw_obstacles(self, r):
        tz = self.travel
        for ob in self.obstacles:
            z = ob.s - tz
            hz = ob.sz * 0.5
            if z + hz < -12.0 or z - hz > 140.0:
                continue

            # 沿坡面俯仰：两端各采样一次地形高度，整个箱体贴着坡走，
            # 这样列车不会一头扎进地里、一头悬空
            y_near = track_y(ob.s - hz)
            y_far = track_y(ob.s + hz)
            base = (y_near + y_far) * 0.5
            pitch = math.atan2(y_near - y_far, ob.sz)
            # 登车列车必须和坡道严格齐平，不做抬升；其余列车避免与弯曲坡面相交
            if ob.kind == "train" and not ob.walkable:
                base += self._train_lift(ob.s, hz, ob.y0)

            # 接地阴影
            self._soft_shadow(r, ob.x, z, ob.sx * 0.5 + 0.16, hz + 0.16)

            mdl = self.models.get(ob.kind)
            if mdl is not None:
                r.mesh(mdl, ob.x, base, z, ob.sx, ob.sy, ob.sz,
                       pitch=pitch, base_color=ob.color)
            elif ob.kind == "train":
                self._draw_train(r, ob, base, z, pitch)
            elif ob.kind == "barrier":
                cy = base + ob.y0 + ob.sy * 0.5
                r.box(ob.x, cy, z, ob.sx, ob.sy, ob.sz, ob.color, pitch=pitch)
                r.box(ob.x, base + 0.30, z, ob.sx + 0.06, 0.20, ob.sz + 0.06,
                      (250, 250, 250), bias=-0.05, pitch=pitch)
                r.box(ob.x, base + 0.62, z, ob.sx + 0.06, 0.18, ob.sz + 0.06,
                      (208, 62, 62), bias=-0.05, pitch=pitch)
                r.box(ob.x, base + ob.y0 + ob.sy - 0.04, z, ob.sx + 0.06, 0.12, ob.sz + 0.06,
                      (252, 208, 122), bias=-0.05, pitch=pitch)
            else:  # bar（要翻滚通过）
                for side in (-1, 1):
                    r.box(ob.x + side * (ob.sx * 0.5 + 0.11), base + 1.30, z,
                          0.22, 2.6, 0.26, (126, 140, 172), pitch=pitch)
                r.box(ob.x, base + ob.y0 + ob.sy * 0.5, z, ob.sx, ob.sy, ob.sz,
                      ob.color, pitch=pitch)
                r.box(ob.x, base + ob.y0 + 0.10, z, ob.sx + 0.06, 0.20, ob.sz + 0.06,
                      (236, 250, 255), bias=-0.05, pitch=pitch)
                r.box(ob.x, base + ob.y0 + ob.sy - 0.05, z, ob.sx + 0.06, 0.14, ob.sz + 0.06,
                      (46, 92, 118), bias=-0.05, pitch=pitch)

    # --- 金币 ---
    def _draw_coins(self, r):
        tz = self.travel
        for c in self.coin_list:
            z = c.s - tz
            if z < -3.0 or z > 116.0:
                continue
            y = track_y(c.s) + c.y
            sp = abs(math.cos(c.spin + self.time * 4.2))
            rx = 0.34 * (0.14 + 0.86 * sp)
            if z > 46.0:      # 远处的金币只画一层，三层细节根本看不出来
                r.disc(c.x, y, z, rx, 0.34, C_GOLD, 6, bias=0.0)
                continue
            r.disc(c.x, y, z, rx, 0.34, (168, 118, 18), 10, bias=0.02)
            r.disc(c.x, y, z, rx * 0.92, 0.31, C_GOLD, 10, bias=0.0)
            if sp > 0.30:
                r.disc(c.x, y, z, rx * 0.48, 0.155, C_GOLD2, 8, bias=-0.03)

    # --- 赛道道具 ---
    def _draw_pickups(self, r):
        tz = self.travel
        for pk in self.pickups:
            z = pk.s - tz
            if z < -3.0 or z > 116.0:
                continue
            y = track_y(pk.s) + pk.y + 0.10 * math.sin(self.time * 3.0 + pk.spin)
            sp = abs(math.cos(pk.spin + self.time * 3.0))
            rx = 0.40 * (0.20 + 0.80 * sp)
            col = PICKUP_COLOR[pk.kind]
            dark = tuple(int(v * 0.48) for v in col)
            r.disc(pk.x, y, z, rx, 0.40, dark, 10, bias=0.03)
            r.disc(pk.x, y, z, rx * 0.92, 0.36, col, 10, bias=0.0)
            if pk.kind == "x2":
                r.disc(pk.x, y, z, rx * 0.42, 0.16, (255, 240, 180), 8, bias=-0.05)
            else:
                r.disc(pk.x, y, z, rx * 0.34, 0.13, (255, 255, 255), 8, bias=-0.05)
            if pk.kind == "board" and z < 40.0:
                r.box(pk.x, y - 0.46, z, 0.78, 0.07, 0.34, col, bias=-0.05)
            elif pk.kind == "jetpack" and z < 40.0:
                r.box(pk.x, y - 0.44, z, 0.22, 0.30, 0.16, (220, 230, 240), bias=-0.05)

    # --- 道具的地面/角色表现 ---
    def _draw_power_visuals(self, r):
        p = self.player
        gy = track_y(self.travel)
        pitch = -math.atan(track_slope(self.travel)) * 0.85

        # 滑板：贴在脚下的扁平板
        if self.power["board"] > 0.0:
            by = gy + p.y + 0.05
            r.box(p.x, by, 0.0, 0.98, 0.09, 0.54, (36, 154, 174), pitch=pitch)
            r.box(p.x, by + 0.06, 0.0, 0.82, 0.04, 0.42, (132, 238, 248), bias=-0.04, pitch=pitch)

        # 磁铁：脚下一圈红色地面光环
        if self.power["magnet"] > 0.0:
            n = 16
            r_in, r_out = 1.10, 1.26
            cz = -0.20
            for i in range(n):
                a0 = 2.0 * math.pi * i / n
                a1 = 2.0 * math.pi * (i + 1) / n
                pts = ((r_in * math.cos(a0), r_in * math.sin(a0)),
                       (r_out * math.cos(a0), r_out * math.sin(a0)),
                       (r_out * math.cos(a1), r_out * math.sin(a1)),
                       (r_in * math.cos(a1), r_in * math.sin(a1)))
                world = [(p.x + dx, cz + dz,
                          track_y(self.travel + cz + dz) + 0.022) for dx, dz in pts]
                r.quad(tuple((wx, wy, wz) for wx, wz, wy in world),
                       (232, 76, 88), (0.0, 1.0, 0.0), bias=1.84, lit=False, cull=False)

        # 喷气背包：背后的尾焰
        if self.power["jetpack"] > 0.0:
            # 尾焰放在角色背后偏外，避免被模型和尾巴挡住
            f = 0.7 + 0.3 * math.sin(self.time * 22.0)
            for sx in (-1, 1):
                r.box(p.x + sx * 0.34, gy + p.y + 0.46, -0.46,
                      0.18, 0.44 + 0.18 * f, 0.16, (255, 138, 46), bias=-0.09)
                r.box(p.x + sx * 0.34, gy + p.y + 0.30, -0.52,
                      0.10, 0.20 + 0.10 * f, 0.10, (255, 232, 170), bias=-0.12)

    # --- 柔和地面阴影（三层叠出渐变感）---
    def _soft_shadow(self, r, x, z, hx, hz):
        for k, col, bias in ((1.00, (38, 43, 57), 1.90),
                             (0.70, (31, 36, 49), 1.88),
                             (0.42, (25, 29, 40), 1.86)):
            a = hx * k
            b = hz * k
            r.quad(self._gquad(x - a, x + a, z - b, z + b, 0.015),
                   col, (0.0, 1.0, 0.0), bias=bias, lit=False, cull=False)

    # --- 玩家阴影 ---
    def _draw_shadow(self, r):
        p = self.player
        s = 0.62 * max(0.40, 1.0 - p.y * 0.26)
        if p.rolling > 0.0:
            s *= 0.82
        self._soft_shadow(r, p.x, 0.1, s, s * 0.9)

    # --- 角色 ---
    def _draw_player(self, r):
        p = self.player
        mdl = self.models.get("player")
        if mdl is not None:
            pitch = -math.atan(track_slope(self.travel)) * 0.85
            # 导入模型没有骨骼：站立时用颠簸+摇摆代替跑步；下滑时整体压到
            # ROLL_H 并前倾，和碰撞盒高度一致，不会出现"站着滑过去"。
            roll_t = clamp(p.rolling / (ROLL_TIME * 0.45), 0.0, 1.0)
            moving = 1.0 - roll_t
            bob = math.sin(p.phase) * 0.035 * moving if p.y <= 0.01 else 0.0
            sway = math.sin(p.phase * 0.5) * 0.08 * moving if p.y <= 0.01 else 0.0
            h = 1.90 + (ROLL_H - 1.90) * roll_t
            d = 0.60 * (1.0 + 0.28 * roll_t)
            # yaw=π：模型按"正面朝 -Z"导出，而角色是背对相机的
            r.mesh(mdl, p.x + clamp(p.tilt * 0.35, -0.18, 0.18),
                   track_y(self.travel) + p.y + bob - 0.03 * roll_t, 0.0,
                   0.86 * (1.0 + 0.06 * roll_t), h, d,
                   yaw=math.pi + sway, pitch=pitch + 0.42 * roll_t)
            return
        x = p.x
        # 站在地形上，并按坡度做整体俯仰（人随坡面倾斜，不会出现悬空的脚）
        y = track_y(self.travel) + p.y
        pitch = -math.atan(track_slope(self.travel)) * 0.85
        cp, sp = math.cos(pitch), math.sin(pitch)
        lean = clamp(p.tilt * 0.35, -0.18, 0.18)

        if p.rolling > 0.0:
            # 翻滚：整体压低
            parts = (
                (-0.16, 0.32, 0.40, 0.21, 0.50, 0.26, C_JEANS),
                (0.16, 0.32, 0.40, 0.21, 0.50, 0.26, C_JEANS),
                (-0.16, 0.12, 0.50, 0.24, 0.14, 0.30, C_SHOE),
                (0.16, 0.12, 0.50, 0.24, 0.14, 0.30, C_SHOE),
                (0.00, 0.44, 0.02, 0.66, 0.56, 0.62, C_HOODIE),
                (-0.34, 0.42, -0.02, 0.16, 0.40, 0.18, C_HOODIE),
                (0.34, 0.42, -0.02, 0.16, 0.40, 0.18, C_HOODIE),
                (0.00, 0.42, -0.36, 0.48, 0.38, 0.20, C_PACK),
                (0.00, 0.74, 0.30, 0.42, 0.36, 0.36, C_SKIN),
                (0.00, 0.88, 0.28, 0.46, 0.12, 0.42, C_CAP),
            )
        else:
            swing = math.sin(p.phase)
            if y > 0.05:                      # 空中姿态
                ls, rs, la, ra = 0.28, -0.20, -0.24, 0.22
            else:
                ls, rs = swing * 0.58, -swing * 0.58
                la, ra = -swing * 0.42, swing * 0.42
            parts = (
                (-0.155, 0.40, ls * 0.45, 0.21, 0.80, 0.25, C_JEANS),
                (0.155, 0.40, rs * 0.45, 0.21, 0.80, 0.25, C_JEANS),
                (-0.155, 0.09, ls * 0.58 + 0.05, 0.24, 0.15, 0.33, C_SHOE),
                (0.155, 0.09, rs * 0.58 + 0.05, 0.24, 0.15, 0.33, C_SHOE),
                (0.00, 0.80, 0.00, 0.56, 0.18, 0.38, C_JEANS),     # 胯
                (0.00, 1.12, 0.00, 0.60, 0.62, 0.40, C_HOODIE),    # 躯干
                (-0.40, 1.34, la * 0.5, 0.17, 0.48, 0.17, C_HOODIE),
                (0.40, 1.34, ra * 0.5, 0.17, 0.48, 0.17, C_HOODIE),
                (0.00, 1.42, -0.08, 0.50, 0.15, 0.36, C_HOODIE),   # 帽兜
                (0.00, 1.24, -0.27, 0.42, 0.40, 0.18, C_PACK),     # 背包
                (0.00, 1.64, 0.00, 0.44, 0.42, 0.42, C_SKIN),      # 头
                (0.00, 1.87, 0.02, 0.48, 0.12, 0.46, C_CAP),       # 帽
                (0.00, 1.83, 0.24, 0.42, 0.07, 0.20, C_CAP),       # 帽檐
            )

        for ox, cy, cz, sx, sy, sz, col in parts:
            ry = cy * cp - cz * sp
            rz = cy * sp + cz * cp
            r.box(x + ox + lean, y + ry, rz, sx, sy, sz, col, pitch=pitch)

    # --- 粒子 / 闪光 ---
    def _draw_particles(self):
        if not self.particles:
            return
        cam = self.cam
        surf = self.screen
        tz = self.travel
        for pt in self.particles:
            c = cam.to_cam((pt[0], track_y(tz + pt[2]) + pt[1], pt[2]))
            if c[2] < NEAR:
                continue
            sx = WIDTH * 0.5 + FOCAL * c[0] / c[2]
            sy = HEIGHT * 0.5 - FOCAL * c[1] / c[2]
            rad = max(1, int(FOCAL * 0.07 * pt[6] / c[2] * 6))
            if rad > 12:
                rad = 12
            col = pt[7]
            if isinstance(col, int):
                col = (255, 220, 120)
            pygame.draw.circle(surf, col, (int(sx), int(sy)), rad)

    def _draw_flash(self):
        a = int(52 * self.flash)
        if a <= 0:
            return
        self.flash_surf.set_alpha(a)
        self.screen.blit(self.flash_surf, (0, 0))

    # --- HUD ---
    def _text(self, txt, font, color, pos, anchor="topleft", shadow=True):
        img = font.render(txt, True, color)
        rect = img.get_rect()
        setattr(rect, anchor, pos)
        if shadow:
            sh = font.render(txt, True, (0, 0, 0))
            self.screen.blit(sh, (rect.x + 2, rect.y + 2))
        self.screen.blit(img, rect)
        return rect

    def _draw_hud(self):
        if self.state == "menu":
            self._draw_menu()
            return
        if self.state == "dead":
            self._draw_gameover()
            return

        score = self.score
        mult = self.multiplier

        self._text(T("分数", "SCORE"), self.f_label, (128, 148, 184), (36, 24))
        self._text(f"{score:06d}", self.f_score, (245, 250, 255), (32, 44))
        self._text(T("最高", "BEST") + f"  {self.best}", self.f_label,
                   (128, 148, 184), (36, 104))
        if mult > 1:
            pulse = 0.5 + 0.5 * math.sin(self.time * 5.0)
            col = mix((255, 190, 80), (255, 246, 190), pulse)
            self._text(f"x{mult}", self.f_mid, col, (232, 30))
        if self.combo > 0:
            self._text(T("连击", "COMBO") + f"  {self.combo}", self.f_label,
                       (196, 172, 120), (36, 132))
        if self.on_train:
            self._text(T("车顶上", "ON THE ROOF"), self.f_label,
                       (132, 224, 196), (36, 158))

        # 金币
        cx = WIDTH - 132
        pygame.draw.circle(self.screen, (168, 118, 18), (cx, 53), 16)
        pygame.draw.circle(self.screen, C_GOLD, (cx, 52), 15)
        pygame.draw.circle(self.screen, C_GOLD2, (cx, 52), 7)
        self._text(str(self.coins), self.f_mid, (255, 240, 190), (cx + 28, 34))

        # 道具倒计时
        py = 86
        for k in ("magnet", "board", "x2", "jetpack"):
            left = self.power[k]
            if left <= 0.0:
                continue
            col = PICKUP_COLOR[k]
            pygame.draw.circle(self.screen, tuple(int(v * 0.45) for v in col), (cx + 2, py + 8), 11)
            pygame.draw.circle(self.screen, col, (cx + 2, py + 8), 9)
            label = {"magnet": "M", "board": "B", "x2": "2", "jetpack": "J"}[k]
            self._text(label, self.f_label, (18, 22, 30), (cx + 2, py + 8), "center", shadow=False)
            ratio = clamp(left / POWER_TIME[k], 0.0, 1.0)
            pygame.draw.rect(self.screen, (32, 40, 54), (cx + 20, py + 3, 74, 9), border_radius=4)
            pygame.draw.rect(self.screen, col, (cx + 20, py + 3, int(74 * ratio), 9), border_radius=4)
            py += 27

        # 首次运行的操作提示
        if self.hint_t > 0.0 and self.hint:
            a = min(1.0, self.hint_t / 0.8)
            panel = pygame.Surface((440, 46), pygame.SRCALPHA)
            panel.fill((8, 12, 20, int(170 * a)))
            self.screen.blit(panel, (WIDTH // 2 - 220, HEIGHT - 116))
            self._text(self.hint, self.f_small, mix((90, 100, 120), (240, 246, 255), a),
                       (WIDTH // 2, HEIGHT - 104), "center")

        # 速度条
        bx, by = 36, HEIGHT - 46
        pygame.draw.rect(self.screen, (36, 44, 62), (bx, by, 180, 8), border_radius=4)
        w = int(180 * clamp((self.speed - SPEED_BASE) / (SPEED_MAX - SPEED_BASE), 0, 1))
        if w > 2:
            pygame.draw.rect(self.screen, (92, 200, 240), (bx, by, w, 8), border_radius=4)
        self._text(f"{self.speed * 3.6:.0f} km/h", self.f_label, (120, 140, 176),
                   (bx + 190, by - 8))
        self._text(T("音效 M:", "SOUND M:") + ("ON" if self.sound.enabled else "OFF"),
                   self.f_label, (110, 130, 160) if self.sound.enabled else (150, 96, 96),
                   (WIDTH - 132, by - 8))

        if self.toast_t > 0.0 and self.toast:
            a = min(1.0, self.toast_t / 0.6)
            self._text(self.toast, self.f_label,
                       mix((70, 76, 92), (216, 236, 226), a),
                       (WIDTH // 2, 140), "center")

        if self.state == "paused":
            self.screen.blit(self.pause_overlay, (0, 0))
            self._text(T("暂停中", "PAUSED"), self.f_big, (230, 240, 255),
                       (WIDTH // 2, HEIGHT // 2), "center")
            self._text(T("按 P 继续", "press P to resume"), self.f_small,
                       (150, 168, 200), (WIDTH // 2, HEIGHT // 2 + 58), "center")
            self._text(T("道具：磁铁吸币 · 滑板免撞一次 · 双倍分 · 喷气背包",
                         "Magnet · Hoverboard · 2X score · Jetpack"), self.f_small,
                       (120, 142, 176), (WIDTH // 2, HEIGHT // 2 + 104), "center")

    def _draw_menu(self):
        self.screen.blit(self.overlay, (0, 0))
        cy = HEIGHT // 2 - 40
        self._text(T("地 铁 跑 酷", "SUBWAY  RUN"), self.f_big, (255, 255, 255),
                   (WIDTH // 2, cy - 150), "center")
        self._text(T("3D · Python 纯手写渲染 · 无尽跑酷", "3D endless runner · pure Python"),
                   self.f_small, (126, 194, 232), (WIDTH // 2, cy - 78), "center")

        pulse = 0.6 + 0.4 * math.sin(self.time * 3.4)
        col = mix((90, 110, 150), (255, 236, 170), pulse)
        self._text(T("按 空格 开始", "PRESS  SPACE  TO  START"), self.f_mid, col,
                   (WIDTH // 2, cy + 150), "center")

        hint = T("← → 换道     ↑ 跳跃     ↓ 翻滚     P 暂停     M 音效     F2 导入模型",
                 "A/D  lanes     SPACE  jump     S  roll     P  pause     M  sound     F2  import")
        self._text(hint, self.f_small, (146, 164, 198), (WIDTH // 2, cy + 208), "center")
        self._text(T("最高分 " + str(self.best), "BEST  " + str(self.best)), self.f_label,
                   (110, 128, 164), (WIDTH // 2, cy + 252), "center")

        if self.model_notes:
            self._text(T("自定义模型：" if self.models else "模型加载失败：",
                         "MODELS  " if self.models else "MODEL ERROR  ")
                       + "  ".join(self.model_notes),
                       self.f_label, (96, 158, 138) if self.models else (196, 108, 96),
                       (WIDTH // 2, cy + 294), "center")

    def _draw_gameover(self):
        a = int(min(1.0, self.dead_t * 3.2) * 200)
        ov = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        ov.fill((8, 10, 18, a))
        self.screen.blit(ov, (0, 0))
        cy = HEIGHT // 2
        self._text(T("撞 上 了 !", "CRASHED!"), self.f_big, (255, 118, 108),
                   (WIDTH // 2, cy - 120), "center")
        self._text(T("本次得分", "SCORE") + f"   {self.score}", self.f_mid,
                   (240, 246, 255), (WIDTH // 2, cy - 30), "center")
        if self.new_record:
            pulse = 0.5 + 0.5 * math.sin(self.time * 6.0)
            self._text(T("★ 新 纪 录 ★", "* NEW  RECORD *"), self.f_small,
                       mix((255, 200, 80), (255, 255, 220), pulse),
                       (WIDTH // 2, cy + 68), "center")
        self._text(T("金币", "COINS") + f"   {self.coins}        " +
                   T("最高", "BEST") + f"   {self.best}",
                   self.f_small, (150, 170, 205), (WIDTH // 2, cy + 28), "center")
        if self.dead_t > 0.35:
            pulse = 0.5 + 0.5 * math.sin(self.time * 4.5)
            col = mix((100, 120, 160), (255, 236, 170), pulse)
            self._text(T("按 R 重新开始", "PRESS  R  TO  RETRY"), self.f_mid, col,
                       (WIDTH // 2, cy + 116), "center")

    # ---------------- 运行时导入模型 ----------------
    def _import_model(self):
        """弹系统文件对话框选一个 .obj，按文件名决定替换哪个槽位。"""
        path = ""
        try:
            import tkinter as tk
            from tkinter import filedialog
            root = tk.Tk()
            root.withdraw()
            try:
                root.attributes("-topmost", True)
            except Exception:
                pass
            path = filedialog.askopenfilename(
                parent=root, title="选择 OBJ 模型（文件名决定槽位：train/barrier/bar/player）",
                filetypes=[("Wavefront OBJ", "*.obj"), ("所有文件", "*.*")])
            root.destroy()
        except Exception as e:
            self.toast = T("无法打开文件对话框：", "dialog failed: ") + str(e)
            self.toast_t = 4.0
            return

        if not path:
            return
        slot = os.path.splitext(os.path.basename(path))[0].strip().lower()
        if slot not in ("train", "barrier", "bar", "player"):
            slot = "train"
        try:
            m = load_obj(path, slot)
            self.models[slot] = m
            self.toast = T("已载入 %s → %s（%d 面）" % (os.path.basename(path), slot, m.tris),
                           "loaded %s -> %s (%d tris)" % (os.path.basename(path), slot, m.tris))
        except Exception as e:
            self.toast = T("载入失败：", "load failed: ") + str(e)
        self.toast_t = 4.0
        print("[models]", self.toast)

    # ---------------- 输入 ----------------
    def handle_event(self, e):
        if e.type == pygame.QUIT:
            return False
        if e.type != pygame.KEYDOWN:
            return True
        k = e.key

        if k == pygame.K_ESCAPE:
            return False
        if k == pygame.K_F2:
            self._import_model()
            return True
        if k == pygame.K_m:
            on = self.sound.toggle()
            self.sound_on = on
            self._save_best()
            self.toast = T("音效已开启", "Sound on") if on else T("音效已关闭", "Sound off")
            self.toast_t = 1.5
            return True

        if self.state == "menu":
            if k in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_UP, pygame.K_w):
                self.start()
        elif self.state == "playing":
            if k in (pygame.K_LEFT, pygame.K_a):
                self.player.move(-1)
            elif k in (pygame.K_RIGHT, pygame.K_d):
                self.player.move(1)
            elif k in (pygame.K_UP, pygame.K_w, pygame.K_SPACE):
                self.player.jump()
                self.sound.play("jump")
            elif k in (pygame.K_DOWN, pygame.K_s):
                self.player.roll()
                self.sound.play("roll")
                # 下滑扬尘：贴地、向两侧散开
                p = self.player
                for _ in range(6):
                    self.particles.append([
                        p.x + random.uniform(-0.3, 0.3), p.ground + 0.06, -0.25,
                        random.uniform(-2.2, 2.2), random.uniform(0.5, 1.6),
                        random.uniform(-1.0, 1.0), random.uniform(0.22, 0.40),
                        (140, 150, 170),
                    ])
            elif k == pygame.K_p:
                self.state = "paused"
        elif self.state == "paused":
            if k == pygame.K_p:
                self.state = "playing"
            elif k == pygame.K_r:
                self.start()
        elif self.state == "dead":
            if self.dead_t > 0.35 and k in (pygame.K_r, pygame.K_SPACE, pygame.K_RETURN):
                self.start()
        return True

    # ---------------- 主循环 ----------------
    def run(self):
        while self.running:
            dt = min(self.clock.tick(FPS) / 1000.0, 1.0 / 30.0)
            for e in pygame.event.get():
                if not self.handle_event(e):
                    self.running = False
                    break
            if not self.running:
                break
            self.update(dt)
            self.draw()
            pygame.display.flip()
        pygame.quit()


def main():
    Game().run()


if __name__ == "__main__":
    main()
