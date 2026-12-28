# -*- coding: utf-8 -*-
"""存档与设置：最高分、音效开关、新手引导状态。

- 文件：`~/.subway_run_3d.json`，字段 `best` / `sound` / `tutorial`。
- 读取失败（不存在、JSON 损坏、字段类型不对）一律回落 `0 / true / false`；
- 写入失败静默忽略（只记一条日志），绝不抛给主流程。
"""

import json
import os

from .log import get_logger

log = get_logger(__name__)

SAVE_NAME = ".subway_run_3d.json"


def default_path():
    """默认存档路径（用户主目录）。"""
    return os.path.join(os.path.expanduser("~"), SAVE_NAME)


class SaveData:
    """一份存档内容。"""

    __slots__ = ("best", "sound_on", "tutorial_done")

    def __init__(self, best=0, sound_on=True, tutorial_done=False):
        self.best = best
        self.sound_on = sound_on
        self.tutorial_done = tutorial_done

    def as_dict(self):
        return {"best": self.best, "sound": self.sound_on,
                "tutorial": self.tutorial_done}

    def __repr__(self):
        return "SaveData(best=%r, sound_on=%r, tutorial_done=%r)" % (
            self.best, self.sound_on, self.tutorial_done)


def load(path=None):
    """读存档；任何异常都回落默认值。"""
    path = path or default_path()
    try:
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
        return SaveData(int(d.get("best", 0)), bool(d.get("sound", True)),
                        bool(d.get("tutorial", False)))
    except FileNotFoundError:
        log.debug("存档不存在，使用默认值: %s", path)
        return SaveData()
    except Exception as exc:
        log.warning("读取存档失败，使用默认值 (%s): %s", path, exc)
        return SaveData()


def save(data, path=None):
    """写存档；成功返回 True，失败返回 False（不抛异常）。"""
    path = path or default_path()
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data.as_dict(), f)
        return True
    except Exception as exc:
        log.warning("写入存档失败 (%s): %s", path, exc)
        return False
