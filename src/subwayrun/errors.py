# -*- coding: utf-8 -*-
"""异常类型。

约定：对外抛出的异常一律继承自标准异常，保证旧代码里
`except ValueError` / `except OSError` / `except Exception` 的捕获行为不变；
新增类型只用于让调用方区分失败原因。
"""


class SubwayRunError(Exception):
    """本项目所有自定义异常的基类。"""


class ModelLoadError(SubwayRunError, ValueError):
    """OBJ/MTL 无法解析或没有任何可用几何。

    继承 `ValueError`：单文件版本的 `load_obj` 抛的就是 `ValueError`，
    外部按 `ValueError` 捕获的代码无需改动。
    """


class SaveError(SubwayRunError, OSError):
    """存档读写失败。

    继承 `OSError`：与旧版本"写存档失败静默忽略、读存档失败回落默认值"
    的语义兼容，调用方仍然可以在 `except OSError` 里处理。
    """
