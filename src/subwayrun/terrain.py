# -*- coding: utf-8 -*-
"""地形：跑道高度只由里程 s 决定。

`track_y(s)` 是三组正弦叠加的解析函数，不存任何状态，因此可以无限延伸、
不会因为里程变大而出现浮点抖动。所有需要"贴地"的地方都只调这两个函数。
"""

import math

from conf.config import (T_A1, T_A2, T_A3, T_P1, T_P2, T_P3, T_W1, T_W2, T_W3)


def track_y(s):
    """里程 s 处的跑道表面高度。"""
    return (T_A1 * math.sin(s * T_W1 + T_P1) +
            T_A2 * math.sin(s * T_W2 + T_P2) +
            T_A3 * math.sin(s * T_W3 + T_P3))


def track_slope(s, h=0.5):
    """里程 s 处的坡度 dy/ds（正 = 上坡）。"""
    return (track_y(s + h) - track_y(s - h)) / (2.0 * h)
