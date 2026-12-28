# -*- coding: utf-8 -*-
"""环境与不变量自检（`python subway_run_3d.py --check` / `python -m subwayrun.selfcheck`）。

设计约定
--------
- **不打开窗口**：显示与音频探测都在离屏（dummy 驱动）下完成；
- **不写用户存档**：存档往返测试落在临时目录；
- **不改动游戏状态**：所有玩法检查都在临时构造的 `World` 上进行；
- **每项独立**：一项失败不影响后续检查，最后统一给结论与退出码。

检查分三类：
1. 运行环境（Python / pygame / 显示 / 音频 / 字体 / 模型 / 存档目录）；
2. 配置不变量（常量表自洽）；
3. 玩法不变量（地形连续、车道保底、坡道与车顶支撑面）。
"""

import logging
import os
import random
import sys
import tempfile

from . import collision, config, models, storage, terrain, worldgen
from .state import World

OK = "OK"
WARN = "WARN"
FAIL = "FAIL"


def _version_tuple(text):
    """把 "2.6.1" 解析成 (2, 6, 1)，避免字符串比较在两位版本号时出错。"""
    parts = []
    for chunk in str(text).split("."):
        digits = "".join(ch for ch in chunk if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts)


class Check:
    """一条检查结果。"""

    __slots__ = ("name", "status", "detail")

    def __init__(self, name, status, detail=""):
        self.name = name
        self.status = status
        self.detail = detail

    @property
    def ok(self):
        return self.status != FAIL

    def __repr__(self):
        return "Check(%r, %r, %r)" % (self.name, self.status, self.detail)


def _run(name, fn):
    """执行一项检查；抛异常一律记为 FAIL，不中断后续检查。"""
    try:
        status, detail = fn()
    except Exception as exc:
        return Check(name, FAIL, "%s: %s" % (type(exc).__name__, exc))
    return Check(name, status, detail)


# ---------------------------------------------------------------------------
# 运行环境
# ---------------------------------------------------------------------------
def check_python():
    v = sys.version_info
    if v >= (3, 8):
        return OK, "%d.%d.%d" % (v[0], v[1], v[2])
    return FAIL, "需要 Python 3.8+，当前 %d.%d" % (v[0], v[1])


def check_pygame():
    import pygame
    ver = pygame.version.ver
    if _version_tuple(ver) >= (2, 5):
        return OK, ver
    return WARN, "建议 pygame ≥ 2.5，当前 %s" % ver


def check_display():
    """离屏创建一个小窗口，确认显示子系统可用。"""
    import pygame
    old = os.environ.get("SDL_VIDEODRIVER")
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    try:
        pygame.display.init()
        surf = pygame.display.set_mode((64, 64))
        w, h = surf.get_size()
        return OK, "离屏 %dx%d 可用" % (w, h)
    finally:
        try:
            pygame.display.quit()
        except Exception:
            pass
        if old is None:
            os.environ.pop("SDL_VIDEODRIVER", None)
        else:
            os.environ["SDL_VIDEODRIVER"] = old


def check_audio():
    """音频不可用只降级为静音，不算失败。"""
    import pygame
    old = os.environ.get("SDL_AUDIODRIVER")
    os.environ["SDL_AUDIODRIVER"] = "dummy"
    try:
        pygame.mixer.init(frequency=22050, size=-8, channels=1, buffer=256)
        return OK, "混音器可用"
    except Exception as exc:
        return WARN, "音频不可用，游戏将静音运行（%s）" % exc
    finally:
        try:
            pygame.mixer.quit()
        except Exception:
            pass
        if old is None:
            os.environ.pop("SDL_AUDIODRIVER", None)
        else:
            os.environ["SDL_AUDIODRIVER"] = old


def check_fonts():
    import pygame
    from . import fonts
    pygame.font.init()
    try:
        path = fonts._find_cjk_font()
    finally:
        try:
            pygame.font.quit()
        except Exception:
            pass
    if path:
        return OK, path
    return WARN, "未找到中文字体，界面将使用英文文案"


def check_models():
    folder = os.path.join(config.BASE_DIR, "models")
    got, notes = models.load_models(folder)
    failed = [n for n in notes if "失败" in n]
    if failed:
        return WARN, "；".join(notes)
    if not got:
        return WARN, "未发现自定义模型，使用内建几何（%s）" % folder
    return OK, "；".join(notes)


def check_save_dir():
    path = storage.default_path()
    folder = os.path.dirname(path) or "."
    if not os.path.isdir(folder):
        return WARN, "目录不存在：%s" % folder
    if not os.access(folder, os.W_OK):
        return WARN, "目录不可写，最高分无法保存：%s" % folder
    return OK, path


# ---------------------------------------------------------------------------
# 配置不变量
# ---------------------------------------------------------------------------
def check_config():
    problems = []
    if len(config.LANES) != 3:
        problems.append("LANES 必须是三条车道")
    if list(config.LANES) != sorted(config.LANES):
        problems.append("LANES 必须递增")
    if any(abs(x) >= config.TRACK_HALF for x in config.LANES):
        problems.append("车道必须落在路面半宽内")
    keys = set(config.POWER_TIME)
    if keys != set(config.PICKUP_COLOR) or keys != set(config.PICKUP_NAME):
        problems.append("道具表 POWER_TIME / PICKUP_COLOR / PICKUP_NAME 不一致")
    if abs(config.RAMP_H - config.TRAIN_ROOF) > 1e-9:
        problems.append("RAMP_H 必须等于 TRAIN_ROOF")
    if not (0.0 < config.FOG_START < config.FOG_END):
        problems.append("雾区间非法")
    if not (config.SPEED_BASE < config.SPEED_MAX):
        problems.append("速度区间非法")
    if config.COMBO_STEP <= 0 or config.COMBO_MAX <= 0:
        problems.append("连击参数非法")
    if config.MAX_MESH_TRIS <= 0 or not config.MODEL_SLOTS:
        problems.append("模型参数非法")
    if not (0.0 < config.MAX_SLOPE < 0.5):
        problems.append("最大坡度超出设计范围")
    if problems:
        return FAIL, "；".join(problems)
    return OK, "常量表自洽（%d 条车道、%d 种道具、%d 个模型槽位）" % (
        len(config.LANES), len(config.POWER_TIME), len(config.MODEL_SLOTS))


# ---------------------------------------------------------------------------
# 玩法不变量
# ---------------------------------------------------------------------------
def check_terrain():
    step = 0.5
    s = 0.0
    prev = terrain.track_y(s)
    worst = 0.0
    while s < 20000.0:
        cur = terrain.track_y(s + step)
        worst = max(worst, abs(cur - prev))
        prev = cur
        s += step
    if worst > 0.2:
        return FAIL, "地形出现跳变：相邻 %.1f 米高差 %.3f" % (step, worst)
    peak = 0.0
    s = 0.0
    while s < 4000.0:
        peak = max(peak, abs(terrain.track_slope(s)))
        s += 0.25
    if peak > config.MAX_SLOPE + 1e-6:
        return FAIL, "实测最大坡度 %.4f 超过 MAX_SLOPE %.4f" % (peak, config.MAX_SLOPE)
    if terrain.track_y(123.456) != terrain.track_y(123.456):
        return FAIL, "track_y 不是确定性函数"
    return OK, "连续（最大相邻高差 %.4f），实测最大坡度 %.4f" % (worst, peak)


def check_lane_invariant():
    """大量生成后，任何里程切片上至少有一条没有列车的车道。"""
    w = World()
    random.seed(20261228)
    for i in range(60):
        s = 100.0 + i * 30.0
        worldgen.spawn_pattern(w, s)
        if i % 6 == 0:
            worldgen.spawn_boarding(w, s + 12.0)
    max_s = max((o.s + o.sz for o in w.obstacles), default=0.0)
    w.travel = 0.0
    while w.travel <= max_s:
        worldgen.ensure_lane_open(w)
        w.travel += 5.0

    violations = 0
    s = -6.0
    while s <= max_s:
        blocked = set()
        for ob in w.obstacles:
            if ob.kind != "train":
                continue
            if ob.s - ob.sz * 0.5 <= s <= ob.s + ob.sz * 0.5:
                for i, lx in enumerate(config.LANES):
                    if abs(ob.x - lx) < 0.4:
                        blocked.add(i)
        if len(blocked) >= 3:
            violations += 1
        s += 3.0
    if violations:
        return FAIL, "有 %d 个里程切片三车道同时被列车占用" % violations
    return OK, "%d 个障碍、%d 列列车，全部切片可通行" % (
        len(w.obstacles), sum(1 for o in w.obstacles if o.kind == "train"))


def check_ramp_support():
    """坡道底 0、坡顶≈车顶；只有脚已接近车顶时才拿到车顶支撑。"""
    w = World()
    random.seed(7)
    worldgen.spawn_boarding(w, 200.0)
    if not w.ramps:
        return FAIL, "spawn_boarding 没有生成坡道"
    rp = w.ramps[0]
    cars = [o for o in w.obstacles if o.walkable]
    if not cars:
        return FAIL, "spawn_boarding 没有生成可通行车厢"
    car = cars[0]
    y_bottom = collision.surface_y(w, rp.s0, rp.x, 0.0)
    y_top = collision.surface_y(w, rp.s0 + rp.length - 0.5, rp.x, 0.0)
    roof_ground = collision.surface_y(w, car.s, car.x, 0.0)
    roof_top = collision.surface_y(w, car.s, car.x, config.TRAIN_ROOF)
    if y_bottom > 0.01:
        return FAIL, "坡底应贴近地面，实测 %.3f" % y_bottom
    if abs(y_top - rp.height) > 0.05:
        return FAIL, "坡顶高度 %.3f 与坡道高度 %.3f 不符" % (y_top, rp.height)
    if roof_ground != 0.0:
        return FAIL, "从地面切入车厢不应获得车顶支撑（实测 %.3f）" % roof_ground
    if abs(roof_top - (car.y0 + config.TRAIN_ROOF)) > 1e-6:
        return FAIL, "车顶支撑高度异常：%.3f" % roof_top
    return OK, "坡顶 %.3f / 车顶 %.3f，侧面切入无支撑" % (y_top, roof_top)


def check_save_roundtrip():
    folder = tempfile.mkdtemp(prefix="subwayrun_selfcheck_")
    path = os.path.join(folder, "save.json")
    data = storage.SaveData(4321, False, True)
    if not storage.save(data, path):
        return FAIL, "写入临时存档失败"
    back = storage.load(path)
    if (back.best, back.sound_on, back.tutorial_done) != (4321, False, True):
        return FAIL, "存档往返不一致：%r" % (back,)
    # 这里故意写一份坏存档，失败路径的告警不应该混进自检报告
    logger = logging.getLogger("subwayrun")
    old_level = logger.level
    logger.setLevel(logging.CRITICAL)
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write("{ 坏掉的 JSON")
        fallback = storage.load(path)
    finally:
        logger.setLevel(old_level)
    if (fallback.best, fallback.sound_on, fallback.tutorial_done) != (0, True, False):
        return FAIL, "损坏存档未回落默认值：%r" % (fallback,)
    return OK, "往返一致，损坏存档回落默认值"


CHECKS = (
    ("Python 版本", check_python),
    ("pygame", check_pygame),
    ("显示子系统（离屏）", check_display),
    ("音频子系统", check_audio),
    ("中文字体", check_fonts),
    ("自定义模型", check_models),
    ("存档目录", check_save_dir),
    ("配置不变量", check_config),
    ("地形连续性", check_terrain),
    ("车道保底", check_lane_invariant),
    ("坡道与车顶支撑", check_ramp_support),
    ("存档往返与容错", check_save_roundtrip),
)


def run_checks():
    """执行全部检查，返回 `Check` 列表。"""
    return [_run(name, fn) for name, fn in CHECKS]


def format_report(checks):
    lines = ["== 3D 地铁跑酷 · 环境与不变量自检 =="]
    for c in checks:
        lines.append("[%-4s] %s%s" % (c.status, c.name, (" — " + c.detail) if c.detail else ""))
    n_fail = sum(1 for c in checks if c.status == FAIL)
    n_warn = sum(1 for c in checks if c.status == WARN)
    lines.append("")
    lines.append("结论：%d 项通过，%d 项警告，%d 项失败" % (
        len(checks) - n_fail - n_warn, n_warn, n_fail))
    return "\n".join(lines)


def run(stream=None):
    """跑全部检查并打印报告，返回进程退出码（0 = 无失败项）。"""
    checks = run_checks()
    print(format_report(checks), file=stream or sys.stdout)
    return 1 if any(c.status == FAIL for c in checks) else 0


def main():
    return run()


if __name__ == "__main__":
    raise SystemExit(main())
