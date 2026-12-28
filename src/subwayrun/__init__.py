# -*- coding: utf-8 -*-
"""3D 地铁跑酷（纯 Python + pygame 软件渲染）—— 模块化实现。

包结构（自底向上，箭头表示依赖方向）::

    config  errors  log          # 叶子模块：常量、异常、日志
      ├─ mathutil  terrain       # 纯函数工具
      ├─ camera  renderer        # 渲染核心
      ├─ models  fonts  audio    # 资源：模型、字体、音效
      ├─ entities  state  storage
      ├─ worldgen  advance  powerups  collision  effects   # 玩法
      ├─ scene  hud  importer  inputmap                     # 表现与交互
      └─ services  simulation  game                         # 装配

常用入口（src/ 布局，包位于 `src/subwayrun`）：

    from subwayrun import Game, main
    python subway_run_3d.py            # 启动游戏（自动把 src 加入 sys.path）
    python subway_run_3d.py --check    # 环境与不变量自检（不开窗口）
    pip install -e .  →  python -m subwayrun / subway-run-3d

`import subway_run_3d` 仍然是等价入口（兼容层见 `subway_run_3d.py`）。
"""

__version__ = "2.3.0"

__all__ = ["Game", "main", "__version__"]


def __getattr__(name):
    """惰性导出 `Game` / `main`，避免导入包时就拉起 pygame 与全部子模块。"""
    if name in ("Game", "main"):
        from . import game
        return getattr(game, name)
    raise AttributeError("module %r has no attribute %r" % (__name__, name))
