# -*- coding: utf-8 -*-
"""配置包：常量、调色板、路径与模型槽位。

用法::

    from conf import LANES, MODELS_DIR          # 直接取常量
    from conf.config import POWER_TIME          # 或指定子模块

本包只放"数值与路径"，不放任何逻辑；`subwayrun` 各模块从这里取数。
"""

from . import config  # noqa: F401
from .config import *  # noqa: F401,F403
