# -*- coding: utf-8 -*-
"""兼容别名：常量与路径已经迁到 `src/conf/config.py`。

重构后配置集中存放在 `src/conf/`（配置目录），本模块只保留为旧导入路径的转发层，
让 `from subwayrun.config import ...` 之类的旧代码继续可用。

新代码请直接用::

    from conf.config import LANES, POWER_TIME
    from conf import MODELS_DIR
"""

from conf.config import *  # noqa: F401,F403
from conf import config as _config

# 显式转发路径常量，避免 star-import 语义变化时丢失
BASE_DIR = _config.BASE_DIR
SRC_DIR = _config.SRC_DIR
ASSET_DIR = _config.ASSET_DIR
MODELS_DIR = _config.MODELS_DIR
FONT_DIR = _config.FONT_DIR
LEGACY_MODELS_DIR = _config.LEGACY_MODELS_DIR

# 私有派生量（如 _ln / _ln2）也一并转发，保证旧模块的同名属性仍然可取
for _name in dir(_config):
    if _name.startswith("_") and not _name.startswith("__"):
        globals()[_name] = getattr(_config, _name)
del _name
