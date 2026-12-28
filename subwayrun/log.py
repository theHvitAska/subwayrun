# -*- coding: utf-8 -*-
"""日志。

设计目标
--------
1. **默认不改变控制台输出**：单文件版本只用 `print("[models] ...")` 输出模型加载结果，
   这里用 `note()` 同时写控制台和日志，文本格式与原来完全一致。
2. **默认安静**：日志级别默认 `WARNING`，只把真正的异常路径写到 stderr；
   需要排查问题时用环境变量 `SUBWAYRUN_LOG_LEVEL=DEBUG` 打开详细日志。
3. **无第三方依赖**：只用标准库 `logging`。

用法
----
    from .log import get_logger, note
    log = get_logger(__name__)
    log.debug("...")
    note("models", "player(322面)")     # 兼容旧的 print("[models] ...")
"""

import logging
import os
import sys

LOGGER_NAME = "subwayrun"
_ENV_LEVEL = "SUBWAYRUN_LOG_LEVEL"
_configured = False


def _level_from_env():
    name = os.environ.get(_ENV_LEVEL, "WARNING").strip().upper()
    return getattr(logging, name, logging.WARNING) if name else logging.WARNING


def configure(level=None, stream=None):
    """初始化根 logger（幂等）。重复调用不会叠加 handler。"""
    global _configured
    root = logging.getLogger(LOGGER_NAME)
    if level is None:
        level = _level_from_env()
    root.setLevel(level)
    if not _configured:
        handler = logging.StreamHandler(stream or sys.stderr)
        handler.setFormatter(logging.Formatter(
            "%(asctime)s %(levelname)-7s %(name)s: %(message)s",
            datefmt="%H:%M:%S"))
        root.addHandler(handler)
        root.propagate = False
        _configured = True
    return root


def get_logger(name=None):
    """取项目 logger；`name` 一般传 `__name__`。"""
    if not _configured:
        configure()
    if not name or name == LOGGER_NAME or not name.startswith(LOGGER_NAME + "."):
        return logging.getLogger(LOGGER_NAME)
    return logging.getLogger(name)


def note(tag, message):
    """保留单文件版本的 `print("[tag] message")`，同时落一条 INFO 日志。"""
    text = "[%s] %s" % (tag, message)
    print(text)
    get_logger().info(text)
