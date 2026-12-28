# -*- coding: utf-8 -*-
"""与渲染无关的小工具：数值钳制、颜色混合。"""

from conf.config import NEAR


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
