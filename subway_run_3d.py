#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""3D 地铁跑酷（Subway Surfers 风格）—— 兼容入口。

重构后核心逻辑在 `src/subwayrun/` 包（src/ 布局），配置在 `src/conf/`、
资源在 `src/asset/`、可选字体在 `src/font/`，本文件保留两个职责：

1. **启动入口不变**：`python subway_run_3d.py` 照旧能跑
   （另支持 `--check` 自检、`--version`、`--log-level`，不带参数时行为不变）；
2. **导入接口不变**：`import subway_run_3d` 仍然能拿到重构前的全部公共符号
   （`Game`、`Renderer`、`Camera`、`Player`、`load_obj`、`track_y`、全部常量……），
   旧的脚本和测试无需修改。

本文件会把 `<项目根>/src` 加入 `sys.path`，因此不需要安装或设置 `PYTHONPATH`；
想直接用 `python -m subwayrun` 时请先 `pip install -e .`，或设置
`PYTHONPATH=src`（Windows：`set PYTHONPATH=src`）。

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

模块说明见 `docs/架构重构方案.md`。
"""

import json          # noqa: F401  （保持旧模块的属性可见）
import math          # noqa: F401
import os            # noqa: F401
import random        # noqa: F401
import sys           # noqa: F401

import pygame        # noqa: F401

# src/ 布局：包在 <项目根>/src/subwayrun 下，这里把 src 加入模块搜索路径，
# 让 `python subway_run_3d.py` 与 `import subway_run_3d` 都不需要额外安装或 PYTHONPATH。
_SRC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "src")
if os.path.isdir(_SRC_DIR) and _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

# 常量与调色板（BASE_DIR / WIDTH / LANES / POWER_TIME / 全部颜色……）
from conf.config import *  # noqa: E402,F401,F403

from subwayrun.audio import SoundBank
from subwayrun.camera import Camera
from subwayrun.entities import Coin, Obstacle, Pickup, Player, Ramp
from subwayrun.errors import ModelLoadError, SaveError, SubwayRunError
from subwayrun.fonts import FONT_FILES, T, get_font
from subwayrun.game import Game, main
from subwayrun.mathutil import clamp, clip_near, mix
from subwayrun.models import Mesh, load_models, load_obj
from subwayrun.renderer import Renderer
from subwayrun.state import World
from subwayrun.storage import SaveData
from subwayrun.terrain import track_slope, track_y
from subwayrun.worldgen import (add_bar, add_barrier, add_train, coin_arc,
                                coin_line, ensure_lane_open, free_lanes,
                                spawn_boarding, spawn_pattern)

# 兜底：私有符号（_BOX_LOCAL / _load_mtl / _find_cjk_font …）与运行期会被改写的
# 模块级状态（CJK_FONT / CN）不在上面的显式导入里，这里按需转发。
_FALLBACK_MODULES = (
    "conf", "conf.config", "subwayrun.config",
    "subwayrun.errors", "subwayrun.log", "subwayrun.mathutil",
    "subwayrun.terrain", "subwayrun.camera", "subwayrun.renderer",
    "subwayrun.models", "subwayrun.fonts", "subwayrun.audio",
    "subwayrun.entities", "subwayrun.state", "subwayrun.storage",
    "subwayrun.worldgen", "subwayrun.advance", "subwayrun.powerups",
    "subwayrun.collision", "subwayrun.effects", "subwayrun.scene",
    "subwayrun.hud", "subwayrun.importer", "subwayrun.inputmap",
    "subwayrun.services", "subwayrun.simulation", "subwayrun.game",
    "subwayrun.selfcheck", "subwayrun.cli",
)


def __getattr__(name):
    if name.startswith("__"):
        raise AttributeError("module %r has no attribute %r" % (__name__, name))
    import importlib
    for mod_name in _FALLBACK_MODULES:
        mod = importlib.import_module(mod_name)
        if hasattr(mod, name):
            return getattr(mod, name)
    raise AttributeError("module %r has no attribute %r" % (__name__, name))


def __dir__():
    names = set(globals())
    for mod_name in _FALLBACK_MODULES:
        import importlib
        mod = importlib.import_module(mod_name)
        names.update(n for n in dir(mod) if not n.startswith("__"))
    return sorted(names)


if __name__ == "__main__":
    from subwayrun.cli import main as _cli_main

    raise SystemExit(_cli_main())
