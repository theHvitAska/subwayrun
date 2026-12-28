# -*- coding: utf-8 -*-
"""运行时导入模型（F2）。

拆成两步，方便单独测试：
- `choose_obj_file()`：弹系统文件对话框，返回 `(path, error)`；
  对话框不可用时 `error` 非空，用户取消时 `path` 为空串。
- `import_model_file(path, models)`：按文件名决定槽位并载入，
  返回 `(ok, 中文提示, 英文提示)`。

界面层负责把提示写进 Toast 并落日志，这里不碰任何 UI 状态。
"""

import os

from conf.config import MODEL_SLOTS
from .log import get_logger
from .models import load_obj

log = get_logger(__name__)


def choose_obj_file():
    """弹系统文件对话框选一个 .obj。返回 `(path, error)`。"""
    path = ""
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        try:
            root.attributes("-topmost", True)
        except Exception:
            pass
        path = filedialog.askopenfilename(
            parent=root, title="选择 OBJ 模型（文件名决定槽位：train/barrier/bar/player）",
            filetypes=[("Wavefront OBJ", "*.obj"), ("所有文件", "*.*")])
        root.destroy()
    except Exception as e:
        log.warning("文件对话框不可用: %s", e)
        return "", str(e)
    return path, ""


def slot_for(path):
    """文件名即槽位；未知文件名一律归到 train。"""
    slot = os.path.splitext(os.path.basename(path))[0].strip().lower()
    return slot if slot in MODEL_SLOTS else "train"


def import_model_file(path, models):
    """载入 OBJ 并写入对应槽位。返回 `(ok, 中文提示, 英文提示)`。"""
    slot = slot_for(path)
    base = os.path.basename(path)
    try:
        m = load_obj(path, slot)
        models[slot] = m
        return (True,
                "已载入 %s → %s（%d 面）" % (base, slot, m.tris),
                "loaded %s -> %s (%d tris)" % (base, slot, m.tris))
    except Exception as e:
        log.warning("导入模型失败 %s: %s", path, e)
        return False, "载入失败：" + str(e), "load failed: " + str(e)
