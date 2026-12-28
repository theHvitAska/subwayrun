# -*- coding: utf-8 -*-
"""粒子特效：生成、更新与绘制。

粒子是 `[x, y, z, vx, vy, vz, life, color]` 的可变列表：
- `x/z` 是相对玩家的世界坐标（玩家恒在 z=0），`y` 是相对跑道表面的高度；
- `life` 递减到 0 即回收；
- `color` 为 RGB 元组；整数 `1` 表示"金币火花"，绘制时统一用金色。

粒子本身不参与任何玩法判定，纯表现。
"""

import random

import pygame

from conf.config import FOCAL, HEIGHT, NEAR, WIDTH
from .terrain import track_y


def burst(w, x, y, z):
    """通用火花（吃金币 / 捡道具）。"""
    for _ in range(9):
        w.particles.append([
            x, y, z,
            random.uniform(-2.4, 2.4), random.uniform(1.0, 5.0), random.uniform(-2.4, 2.4),
            random.uniform(0.25, 0.5), 1,
        ])


def landing_dust(w):
    """落地扬尘。"""
    p = w.player
    for _ in range(7):
        w.particles.append([
            p.x + random.uniform(-0.35, 0.35),
            p.y + random.uniform(0.05, 0.25),
            random.uniform(-0.35, 0.35),
            random.uniform(-2.6, 2.6), random.uniform(0.6, 2.6), random.uniform(-1.2, 1.2),
            random.uniform(0.22, 0.42), (150, 168, 200),
        ])


def roll_dust(w):
    """下滑扬尘：贴地、向两侧散开。"""
    p = w.player
    for _ in range(6):
        w.particles.append([
            p.x + random.uniform(-0.3, 0.3), p.ground + 0.06, -0.25,
            random.uniform(-2.2, 2.2), random.uniform(0.5, 1.6),
            random.uniform(-1.0, 1.0), random.uniform(0.22, 0.40),
            (140, 150, 170),
        ])


def board_burst(w):
    """滑板挡下撞击时的碎片。"""
    p = w.player
    for _ in range(18):
        w.particles.append([
            p.x + random.uniform(-0.5, 0.5), p.y + random.uniform(0.1, 0.9), -0.2,
            random.uniform(-4, 4), random.uniform(1, 6), random.uniform(-2, 2),
            random.uniform(0.25, 0.6), (110, 232, 240),
        ])


def crash_burst(w):
    """撞车爆散。"""
    p = w.player
    for _ in range(26):
        w.particles.append([
            p.x + random.uniform(-0.4, 0.4),
            p.y + random.uniform(0.2, 1.6),
            random.uniform(-0.4, 0.4),
            random.uniform(-3, 3), random.uniform(2, 9), random.uniform(-3, 3),
            random.uniform(0.5, 1.1), random.choice((200, 240, 255)),
        ])


def update_particles(w, dt):
    alive = []
    for pt in w.particles:
        pt[6] -= dt
        if pt[6] <= 0:
            continue
        pt[3] *= 0.96
        pt[5] *= 0.96
        pt[4] -= 14.0 * dt
        pt[0] += pt[3] * dt
        pt[1] += pt[4] * dt
        pt[2] += pt[5] * dt - (w.speed * dt if w.state == "playing" else 0.0)
        alive.append(pt)
    w.particles = alive


def draw_particles(screen, cam, w):
    if not w.particles:
        return
    tz = w.travel
    for pt in w.particles:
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
        pygame.draw.circle(screen, col, (int(sx), int(sy)), rad)
