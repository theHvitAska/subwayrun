# -*- coding: utf-8 -*-
"""关卡生成与可通行性保障。

职责：按里程在雾里生成障碍/金币/道具，并保证"任何里程切片上至少留一条没有
列车的车道"。本模块只往 `World` 的对象表里追加元素，不负责推进与回收
（那部分在 `advance`），也不判定碰撞。

随机数直接用标准库 `random` 模块，调用顺序与单文件版本完全一致，
因此固定种子后的关卡序列可复现。
"""

import math
import random

from conf.config import (LANES, ONCOMING_SPEED, PICKUP_CHANCE, RAMP_LEN,
                     TRAIN_COLORS, TRAIN_ROOF)
from .entities import Coin, Obstacle, Pickup, Ramp
from .terrain import track_slope


def add_train(w, lane, s):
    car = Obstacle("train", LANES[lane], 0.12, s, 2.06, 2.5,
                   random.uniform(7.0, 10.5), random.choice(TRAIN_COLORS))
    # 车头在近端(-z)，因此迎面行驶 = 里程递减
    car.moving = True
    car.move_speed = random.uniform(2.0, min(3.5, ONCOMING_SPEED))
    w.obstacles.append(car)


def add_barrier(w, lane, s):
    w.obstacles.append(Obstacle(
        "barrier", LANES[lane], 0.0, s, 2.0, 0.86, 0.55, (232, 140, 58)))


def add_bar(w, lane, s):
    w.obstacles.append(Obstacle(
        "bar", LANES[lane], 1.55, s, 2.0, 1.05, 0.55, (84, 196, 232)))


def coin_line(w, lane, s, n):
    for i in range(n):
        w.coin_list.append(Coin(LANES[lane], 1.05, s + i * 2.3))


def coin_arc(w, lane, s, n):
    for i in range(n):
        u = i / max(1, n - 1)
        w.coin_list.append(
            Coin(LANES[lane], 1.0 + 1.15 * math.sin(math.pi * u), s + (i - n * 0.5) * 2.0))


def free_lanes(w, s):
    """里程 s 附近没有障碍占用的车道。"""
    busy = set()
    for ob in w.obstacles:
        if abs(ob.s - s) < 7.0:
            for i, lx in enumerate(LANES):
                if abs(ob.x - lx) < 0.3:
                    busy.add(i)
    return [i for i in range(3) if i not in busy]


def spawn_pattern(w, s):
    r = random.random()
    lanes = (0, 1, 2)
    if r < 0.26:
        lane = random.choice(lanes)
        add_train(w, lane, s)
        coin_line(w, random.choice([l for l in lanes if l != lane]), s - 4.0, 5)
    elif r < 0.46:
        free = random.choice(lanes)
        for l in lanes:
            if l != free:
                add_train(w, l, s + random.uniform(-1.5, 1.5))
        coin_line(w, free, s - 7.0, 9)
    elif r < 0.64:
        blocked = random.sample(lanes, 2)
        for l in blocked:
            add_barrier(w, l, s)
        coin_arc(w, random.choice(blocked), s, 7)
    elif r < 0.80:
        blocked = random.sample(lanes, random.choice((1, 2)))
        for l in blocked:
            add_bar(w, l, s)
        free = [l for l in lanes if l not in blocked]
        coin_line(w, random.choice(free), s - 2.0, 4)
    elif r < 0.92:
        for l in lanes:
            add_barrier(w, l, s)
        coin_arc(w, 1, s, 9)
    else:
        coin_line(w, random.choice(lanes), s, 6)

    # 道具放在障碍前方 10 米的空道上，避免一捡起来就撞车
    if random.random() < PICKUP_CHANCE:
        for offset in (-10.0, 12.0, -16.0):
            free = free_lanes(w, s + offset)
            if free:
                kind = random.choice(("magnet", "board", "x2", "jetpack"))
                w.pickups.append(
                    Pickup(kind, LANES[random.choice(free)], s + offset))
                break


def spawn_boarding(w, s):
    """在一段空出来的轨道上放坡道 + 可进入的车厢。"""
    lane = random.choice((0, 2))
    sz = random.uniform(8.0, 10.0)
    near = s + RAMP_LEN
    far = near + sz
    # 清空这一整段，保证另外两条车道始终可通行
    w.obstacles = [o for o in w.obstacles
                   if not (o.s + o.sz * 0.5 > s - 6.0 and o.s - o.sz * 0.5 < far + 6.0)]
    w.ramps = [rp for rp in w.ramps
               if not (rp.s0 + rp.length > s - 6.0 and rp.s0 < far + 6.0)]
    car = Obstacle("train", LANES[lane], 0.0, near + sz * 0.5,
                   2.06, 2.5, sz, random.choice(TRAIN_COLORS))
    car.walkable = True
    w.obstacles.append(car)
    # 车顶贴坡后的实际高度：2.5 * cos(坡角)
    roof_h = 2.5 * math.cos(math.atan(track_slope(near)))
    w.ramps.append(Ramp(lane, s, RAMP_LEN, roof_h))
    for i in range(6):
        u = i / 5.0
        w.coin_list.append(Coin(LANES[lane], roof_h * u + 0.95, s + u * RAMP_LEN))
    for z in range(int(sz / 2.0)):
        w.coin_list.append(Coin(LANES[lane], TRAIN_ROOF + 0.95, near + 1.2 + z * 2.0))


def ensure_lane_open(w):
    """任何里程切片上都至少留一条没有列车的车道。

    矮栏和横杆可以跳/滚通过，所以不算封路；只有列车算不可通行。
    登车用的静止列车也算占用一条车道，但它所在的坡道是可走的。
    """
    trains = [o for o in w.obstacles if o.kind == "train"]
    if len(trains) < 3:
        return
    s = w.travel - 6.0
    while s <= w.travel + 140.0:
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
            if victim in w.obstacles:
                w.obstacles.remove(victim)
            trains = [o for o in trains if o is not victim]
        s += 3.0
