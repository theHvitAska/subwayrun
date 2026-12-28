# -*- coding: utf-8 -*-
"""3D 场景绘制：把 `World` 里的对象变成面片交给 `Renderer`。

只读 `World`，不修改任何玩法状态（唯一的"写"是往渲染器面片队列里追加）。
绘制顺序即画家算法的层序，必须与单文件版本一致：

    地面 → 墙体 → 坡道 → 金币 → 道具 → 障碍 → 玩家阴影 → 道具特效 → 玩家

玩家阴影要画在障碍之后、角色之前；坡道带 `bias` 压在地面之上。
"""

import math
import random

import pygame

from conf.config import (AD_COLORS, BG_GLOW, BG_PAD, C_CAP, C_GOLD, C_GOLD2,
                     C_HOODIE, C_JEANS, C_LINE, C_NEON, C_PACK, C_SHOE, C_SKIN,
                     FOCAL, GROUND_A, GROUND_B, HEIGHT, HORIZON_GLOW, PICKUP_COLOR,
                     RAMP_HALF, ROLL_H, ROLL_TIME, SKY_BOT, SKY_TOP, TRACK_HALF,
                     WIDTH, ZONES)
from .mathutil import clamp, mix
from .terrain import track_slope, track_y


# ---------------------------------------------------------------------------
# 天空
# ---------------------------------------------------------------------------
def make_background():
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


def draw_background(screen, bg, cam_pitch):
    """天空随相机俯仰上下滑动，让光带始终落在地平线上。"""
    bg_y = int(HEIGHT * 0.5 + FOCAL * math.tan(cam_pitch)) - BG_GLOW
    screen.blit(bg, (0, bg_y))


# ---------------------------------------------------------------------------
# 地形辅助：让平面贴合起伏的跑道
# ---------------------------------------------------------------------------
def gquad(travel, x0, x1, z0, z1, lift=0.0):
    y0 = track_y(travel + z0) + lift
    y1 = track_y(travel + z1) + lift
    return ((x0, y0, z0), (x1, y0, z0), (x1, y1, z1), (x0, y1, z1))


def wquad(travel, x, yb, yt, z0, z1):
    y0 = track_y(travel + z0)
    y1 = track_y(travel + z1)
    return ((x, y0 + yb, z0), (x, y1 + yb, z1),
            (x, y1 + yt, z1), (x, y0 + yt, z0))


# ---------------------------------------------------------------------------
# 登车坡道
# ---------------------------------------------------------------------------
def draw_ramps(r, w):
    tz = w.travel
    for rp in w.ramps:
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


# ---------------------------------------------------------------------------
# 地面
# ---------------------------------------------------------------------------
def draw_ground(r, w):
    travel = w.travel
    seg = 2.0
    off = travel % seg
    idx0 = int(travel / seg)
    z = -14.0 - off
    for i in range(58):          # 近处 2 米一格，保证坡面细腻
        zz = z + i * seg
        if zz > 100.0:
            break
        c = GROUND_A if (i + idx0) % 2 == 0 else GROUND_B
        r.quad(gquad(travel, -5.15, 5.15, zz, zz + seg), c,
               (0.0, 1.0, 0.0), bias=2.0, cull=False)
    # 远处已经完全被雾吃掉，用 8 米一格，省掉一大半四边形
    seg = 8.0
    far = max(z + 58 * 2.0, 100.0)
    off2 = (travel + far) % seg
    zz = far - off2
    for i in range(14):
        if zz > 180.0:
            break
        r.quad(gquad(travel, -5.15, 5.15, zz, zz + seg), GROUND_A,
               (0.0, 1.0, 0.0), bias=2.0, cull=False)
        zz += seg

    # 车道虚线
    seg = 5.2
    off = travel % seg
    z = -14.0 - off
    for side in (-1, 1):
        x = side * 1.175
        for i in range(34):
            zz = z + i * seg
            if zz > 100.0:
                break
            r.quad(gquad(travel, x - 0.07, x + 0.07, zz, zz + 2.6, 0.02),
                   C_LINE, (0.0, 1.0, 0.0), bias=1.3, lit=False, cull=False)

    # 跑道外缘亮带（分成小段，保证画家算法排序正确）
    seg = 6.0
    off = travel % seg
    z = -14.0 - off
    for side in (-1, 1):
        x = side * (TRACK_HALF - 0.16)
        for i in range(30):
            zz = z + i * seg
            if zz > 100.0:
                break
            r.quad(gquad(travel, x - 0.10, x + 0.10, zz, zz + seg - 0.4, 0.03),
                   (70, 90, 126), (0.0, 1.0, 0.0), bias=1.25, lit=False, cull=False)


# ---------------------------------------------------------------------------
# 两侧墙体
# ---------------------------------------------------------------------------
def draw_walls(r, w):
    travel = w.travel
    seg = 6.0
    off = travel % seg
    idx0 = int(travel / seg)
    zbase = -14.0 - off
    for side in (-1, 1):
        x = side * (TRACK_HALF + 0.35)
        nx = -side
        for i in range(30):
            z = zbase + i * seg
            if z > 168.0:
                break
            alt = (i + idx0) % 2 == 0
            zone = int((travel + z) / 260.0) % len(ZONES)
            c = ZONES[zone][0 if alt else 1]
            # 每 9 格换一整块广告墙板：平铺替换而不是贴片，避免共面闪烁
            is_ad = z < 72.0 and (i + idx0) % 9 == 0
            if is_ad:
                c = AD_COLORS[(i + idx0) // 9 % len(AD_COLORS)]
            if z < 72.0:
                # 近处墙面分上下两段，靠色阶做出光照层次（两块互不重叠）
                upper = c if is_ad else mix(c, (196, 212, 240), 0.10)
                r.quad(wquad(travel, x, 0.45, 2.05, z, z + seg),
                       c, (nx, 0.0, 0.0), bias=0.6)
                r.quad(wquad(travel, x, 2.05, 3.6, z, z + seg),
                       upper, (nx, 0.0, 0.0), bias=0.6)
            else:
                r.quad(wquad(travel, x, 0.45, 3.6, z, z + seg),
                       c, (nx, 0.0, 0.0), bias=0.6)
            if z > 72.0:      # 远处只保留主墙面，细节已不足一像素
                continue
            # 踢脚
            r.quad(wquad(travel, x, 0.0, 0.45, z, z + seg),
                   (54, 60, 80), (nx, 0.0, 0.0), bias=0.62)
            # 分缝
            r.quad(wquad(travel, x - side * 0.01, 0.45, 3.6, z, z + 0.16),
                   (50, 56, 74), (nx, 0.0, 0.0), bias=0.58)
            # 顶部灯槽
            r.quad(wquad(travel, x - side * 0.03, 3.30, 3.52, z + 0.35, z + seg - 0.35),
                   (118, 110, 88) if alt else (96, 90, 74),
                   (nx, 0.0, 0.0), bias=0.55, lit=False)
            # 霓虹灯条
            if (i + idx0) % 3 == 0:
                nc = C_NEON[(i + idx0) // 3 % 2]
                r.quad(wquad(travel, x - side * 0.03, 2.56, 2.68, z + 0.9, z + seg - 1.4),
                       nc, (nx, 0.0, 0.0), bias=0.55, lit=False)


# ---------------------------------------------------------------------------
# 列车：整节车厢是一组互不重叠的平铺面片
# ---------------------------------------------------------------------------
def draw_train(r, ob, base, z, pitch):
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


def train_lift(s, hz, y0):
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


# ---------------------------------------------------------------------------
# 障碍物
# ---------------------------------------------------------------------------
def draw_obstacles(r, w, models):
    tz = w.travel
    for ob in w.obstacles:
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
            base += train_lift(ob.s, hz, ob.y0)

        # 接地阴影
        soft_shadow(r, tz, ob.x, z, ob.sx * 0.5 + 0.16, hz + 0.16)

        mdl = models.get(ob.kind)
        if mdl is not None:
            r.mesh(mdl, ob.x, base, z, ob.sx, ob.sy, ob.sz,
                   pitch=pitch, base_color=ob.color)
        elif ob.kind == "train":
            draw_train(r, ob, base, z, pitch)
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


# ---------------------------------------------------------------------------
# 金币
# ---------------------------------------------------------------------------
def draw_coins(r, w):
    tz = w.travel
    for c in w.coin_list:
        z = c.s - tz
        if z < -3.0 or z > 116.0:
            continue
        y = track_y(c.s) + c.y
        sp = abs(math.cos(c.spin + w.time * 4.2))
        rx = 0.34 * (0.14 + 0.86 * sp)
        if z > 46.0:      # 远处的金币只画一层，三层细节根本看不出来
            r.disc(c.x, y, z, rx, 0.34, C_GOLD, 6, bias=0.0)
            continue
        r.disc(c.x, y, z, rx, 0.34, (168, 118, 18), 10, bias=0.02)
        r.disc(c.x, y, z, rx * 0.92, 0.31, C_GOLD, 10, bias=0.0)
        if sp > 0.30:
            r.disc(c.x, y, z, rx * 0.48, 0.155, C_GOLD2, 8, bias=-0.03)


# ---------------------------------------------------------------------------
# 赛道道具
# ---------------------------------------------------------------------------
def draw_pickups(r, w):
    tz = w.travel
    for pk in w.pickups:
        z = pk.s - tz
        if z < -3.0 or z > 116.0:
            continue
        y = track_y(pk.s) + pk.y + 0.10 * math.sin(w.time * 3.0 + pk.spin)
        sp = abs(math.cos(pk.spin + w.time * 3.0))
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


# ---------------------------------------------------------------------------
# 道具的地面/角色表现
# ---------------------------------------------------------------------------
def draw_power_visuals(r, w):
    p = w.player
    gy = track_y(w.travel)
    pitch = -math.atan(track_slope(w.travel)) * 0.85

    # 滑板：贴在脚下的扁平板
    if w.power["board"] > 0.0:
        by = gy + p.y + 0.05
        r.box(p.x, by, 0.0, 0.98, 0.09, 0.54, (36, 154, 174), pitch=pitch)
        r.box(p.x, by + 0.06, 0.0, 0.82, 0.04, 0.42, (132, 238, 248), bias=-0.04, pitch=pitch)

    # 磁铁：脚下一圈红色地面光环
    if w.power["magnet"] > 0.0:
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
                      track_y(w.travel + cz + dz) + 0.022) for dx, dz in pts]
            r.quad(tuple((wx, wy, wz) for wx, wz, wy in world),
                   (232, 76, 88), (0.0, 1.0, 0.0), bias=1.84, lit=False, cull=False)

    # 喷气背包：背后的尾焰
    if w.power["jetpack"] > 0.0:
        # 尾焰放在角色背后偏外，避免被模型和尾巴挡住
        f = 0.7 + 0.3 * math.sin(w.time * 22.0)
        for sx in (-1, 1):
            r.box(p.x + sx * 0.34, gy + p.y + 0.46, -0.46,
                  0.18, 0.44 + 0.18 * f, 0.16, (255, 138, 46), bias=-0.09)
            r.box(p.x + sx * 0.34, gy + p.y + 0.30, -0.52,
                  0.10, 0.20 + 0.10 * f, 0.10, (255, 232, 170), bias=-0.12)


# ---------------------------------------------------------------------------
# 柔和地面阴影（三层叠出渐变感）
# ---------------------------------------------------------------------------
def soft_shadow(r, travel, x, z, hx, hz):
    for k, col, bias in ((1.00, (38, 43, 57), 1.90),
                         (0.70, (31, 36, 49), 1.88),
                         (0.42, (25, 29, 40), 1.86)):
        a = hx * k
        b = hz * k
        r.quad(gquad(travel, x - a, x + a, z - b, z + b, 0.015),
               col, (0.0, 1.0, 0.0), bias=bias, lit=False, cull=False)


def draw_shadow(r, w):
    p = w.player
    s = 0.62 * max(0.40, 1.0 - p.y * 0.26)
    if p.rolling > 0.0:
        s *= 0.82
    soft_shadow(r, w.travel, p.x, 0.1, s, s * 0.9)


# ---------------------------------------------------------------------------
# 角色
# ---------------------------------------------------------------------------
def draw_player(r, w, models):
    p = w.player
    mdl = models.get("player")
    if mdl is not None:
        pitch = -math.atan(track_slope(w.travel)) * 0.85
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
               track_y(w.travel) + p.y + bob - 0.03 * roll_t, 0.0,
               0.86 * (1.0 + 0.06 * roll_t), h, d,
               yaw=math.pi + sway, pitch=pitch + 0.42 * roll_t)
        return
    x = p.x
    # 站在地形上，并按坡度做整体俯仰（人随坡面倾斜，不会出现悬空的脚）
    y = track_y(w.travel) + p.y
    pitch = -math.atan(track_slope(w.travel)) * 0.85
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


# ---------------------------------------------------------------------------
# 场景总装
# ---------------------------------------------------------------------------
def draw_world(r, w, models):
    """按画家算法层序把整个 3D 场景压进渲染器面片队列。"""
    draw_ground(r, w)
    draw_walls(r, w)
    draw_ramps(r, w)
    draw_coins(r, w)
    draw_pickups(r, w)
    draw_obstacles(r, w, models)
    draw_shadow(r, w)
    draw_power_visuals(r, w)
    draw_player(r, w, models)
