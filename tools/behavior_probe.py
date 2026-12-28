#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""行为探针：离屏 + 固定随机种子 + 脚本化机器人，逐帧记录状态与像素指纹。

用途
----
重构前后用同一份脚本各跑一次，比对输出是否逐帧一致，用来证明
"只搬代码、不改行为"。探针只依赖 `subway_run_3d` 的对外接口，
因此对重构前后的两个版本都能直接运行。

用法
----
    python tools/behavior_probe.py <输出.json> [帧数] [种子] [bot|crash]

注意
----
- 存档路径被重定向到临时文件，不会污染 `~/.subway_run_3d.json`。
- 探针自己使用独立的 `random.Random`，不干扰游戏自身的随机序列。
"""

import hashlib
import json
import os
import random
import sys
import tempfile

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
for _path in (SRC, ROOT):
    if os.path.isdir(_path) and _path not in sys.path:
        sys.path.insert(0, _path)

import pygame  # noqa: E402

import subway_run_3d as gm  # noqa: E402

TMP_SAVE = os.path.join(tempfile.gettempdir(), "subwayrun_probe_save.json")
DT = 1.0 / 60.0
PIXEL_EVERY = 30
SAMPLE_EVERY = 120
POWER_KINDS = ("magnet", "board", "x2", "jetpack")


class ProbeGame(gm.Game):
    """只重写存档路径，其余行为与正式版本完全一致。"""

    def _best_path(self):
        return TMP_SAVE


def snapshot(g):
    p = g.player
    obs = sorted(
        (o.kind, round(o.x, 4), round(o.s, 4), round(o.sz, 4),
         bool(o.moving), bool(o.walkable))
        for o in g.obstacles)
    return {
        "state": g.state,
        "travel": round(g.travel, 6),
        "dist": round(g.dist, 6),
        "speed": round(g.speed, 6),
        "score": g.score,
        "coins": g.coins,
        "combo": g.combo,
        "combo_t": round(g.combo_t, 6),
        "invuln": round(g.invuln, 6),
        "power": {k: round(v, 6) for k, v in sorted(g.power.items())},
        "player": [p.lane, round(p.x, 6), round(p.y, 6), round(p.vy, 6),
                   round(p.rolling, 6), round(p.ground, 6), round(p.phase, 6)],
        "counts": [len(g.obstacles), len(g.coin_list), len(g.pickups),
                   len(g.ramps), len(g.particles)],
        "on_train": bool(g.on_train),
        "best": g.best,
        "spawn": [round(g.next_spawn, 6), round(g.next_boarding, 6)],
        "camera": [round(g.cam_x, 6), round(g.cam_roll, 6), round(g.cam_pitch, 6)],
        "fx": [round(g.flash, 6), round(g.shake, 6), round(g.toast_t, 6),
               round(g.hint_t, 6)],
        "toast": g.toast,
        "hint": g.hint,
        "faces": len(g.renderer.faces),
        "obstacles": obs,
    }


def digest(obj):
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.md5(raw).hexdigest()


def pixel_hash(surface):
    return hashlib.md5(pygame.image.tostring(surface, "RGB")).hexdigest()


def free_lane(g, s_from, s_to):
    """返回在 [s_from, s_to] 里程区间内没有列车的车道索引。"""
    blocked = set()
    for ob in g.obstacles:
        if ob.kind != "train":
            continue
        if ob.s + ob.sz * 0.5 < s_from or ob.s - ob.sz * 0.5 > s_to:
            continue
        for i, lx in enumerate(gm.LANES):
            if abs(ob.x - lx) < 0.4:
                blocked.add(i)
    return [i for i in range(3) if i not in blocked]


def decide(g, mode="bot"):
    """脚本化机器人：只读游戏状态，返回本帧按键列表。

    mode="bot"   会躲列车、跳矮栏、滚横杆、优先上坡道；
    mode="crash" 完全不操作，用来覆盖"撞车 → 结算 → 重开"这条路径。
    """
    if g.state == "menu":
        return [pygame.K_SPACE]
    if g.state == "dead":
        return [pygame.K_r] if g.dead_t > 0.5 else []
    if g.state == "paused":
        return [pygame.K_p]
    if mode == "crash":
        return []

    p = g.player
    acts = []

    # 坡道优先：尽量走上去，覆盖车顶通行
    for rp in g.ramps:
        d = rp.s0 - g.travel
        if -2.0 < d < 45.0 and not g.on_train:
            if p.lane < rp.lane:
                return [pygame.K_RIGHT]
            if p.lane > rp.lane:
                return [pygame.K_LEFT]
            break

    # 当前车道最近的威胁
    threat = None
    for ob in g.obstacles:
        dz = ob.s - g.travel
        if not (-1.0 < dz < 18.0):
            continue
        if abs(ob.x - p.x) > 1.15:
            continue
        if threat is None or dz < threat[0]:
            threat = (dz, ob)
    if threat is None:
        return acts

    dz, ob = threat
    if ob.kind == "train":
        if ob.walkable and p.y >= gm.TRAIN_ROOF - 0.2:
            return acts
        lanes = free_lane(g, ob.s - ob.sz * 0.5 - 4.0, ob.s + ob.sz * 0.5 + 4.0)
        if lanes and p.lane in lanes:
            return acts
        if lanes:
            target = min(lanes, key=lambda i: abs(i - p.lane))
            return [pygame.K_RIGHT if target > p.lane else pygame.K_LEFT]
        return acts
    if ob.kind == "barrier":
        if dz < 6.5 and p.y <= p.ground + 0.05:
            return [pygame.K_UP]
        return acts
    if ob.kind == "bar":
        if dz < 6.0 and p.rolling <= 0.0:
            return [pygame.K_DOWN]
        return acts
    return acts


def run(frames, seed, mode="bot"):
    if os.path.exists(TMP_SAVE):
        os.remove(TMP_SAVE)
    random.seed(seed)
    g = ProbeGame()
    script = random.Random(seed ^ 0x5A5A)

    hashes = []
    pixels = {}
    samples = []
    deaths = 0
    last_state = g.state

    for frame in range(frames):
        acts = decide(g, mode)
        # 固定脚本事件：暂停/继续、音效开关、道具注入
        if frame == 500:
            acts = [pygame.K_p]
        elif frame == 520:
            acts = [pygame.K_p]
        elif frame in (900, 1400):
            acts = [pygame.K_m]
        if g.state == "playing" and frame % 450 == 200:
            kind = POWER_KINDS[(frame // 450) % len(POWER_KINDS)]
            g.pickups.append(gm.Pickup(kind, g.player.target_x, g.travel + 26.0))
        # 偶尔乱按，制造非最优但确定的输入
        if g.state == "playing" and frame % 173 == 0:
            acts = acts + [script.choice((pygame.K_LEFT, pygame.K_RIGHT,
                                          pygame.K_UP, pygame.K_DOWN))]

        for key in acts:
            g.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key))

        g.update(DT)
        g.draw()

        if g.state == "dead" and last_state != "dead":
            deaths += 1
        last_state = g.state

        snap = snapshot(g)
        hashes.append(digest(snap))
        if frame % SAMPLE_EVERY == 0:
            samples.append({"frame": frame, "snapshot": snap})
        if frame % PIXEL_EVERY == 0:
            pixels[str(frame)] = pixel_hash(g.screen)

    return {
        "frames": frames,
        "seed": seed,
        "mode": mode,
        "deaths": deaths,
        "final_state": g.state,
        "hashes": hashes,
        "pixels": pixels,
        "samples": samples,
    }


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    out = sys.argv[1]
    frames = int(sys.argv[2]) if len(sys.argv) > 2 else 3000
    seed = int(sys.argv[3]) if len(sys.argv) > 3 else 20261228
    mode = sys.argv[4] if len(sys.argv) > 4 else "bot"
    result = run(frames, seed, mode)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False)
    print("mode=%s frames=%d deaths=%d final=%s digest=%s -> %s" % (
        result["mode"], result["frames"], result["deaths"], result["final_state"],
        digest(result["hashes"]), out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
