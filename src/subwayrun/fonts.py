# -*- coding: utf-8 -*-
"""字体与本地化。

- 优先使用 `src/font/` 里随项目分发的字体（放进去即生效，便于离线/无中文字体环境）；
- 其次直接按路径找系统中文字体：比 `pygame.font.match_font` 可靠得多。
  有些 Windows 机器的字体注册表里存在非法项，`match_font` / `SysFont` 会直接抛
  `TypeError: expected str, bytes or os.PathLike object, not int`，导致游戏一启动就崩。
- 找不到中文字体时 `CN=False`，`T()` 统一回落英文文案，界面依然可读。

模块级状态只有三个：`CJK_FONT`（字体路径）、`CN`（是否中文）、`_FONT_CACHE`。
`init()` 必须在创建任何字体前调用一次（`Game.__init__` 会调用）。
"""

import os

import pygame

from conf.config import FONT_DIR
from .log import get_logger

log = get_logger(__name__)

FONT_FILES = (
    r"C:/Windows/Fonts/msyh.ttc",
    r"C:/Windows/Fonts/msyhbd.ttc",
    r"C:/Windows/Fonts/msyhl.ttc",
    r"C:/Windows/Fonts/simhei.ttf",
    r"C:/Windows/Fonts/Deng.ttf",
    r"C:/Windows/Fonts/simsun.ttc",
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
)

CJK_FONT = None
CN = False
_FONT_CACHE = {}


BUNDLED_FONT_EXT = (".ttf", ".ttc", ".otf")


def _usable_font(path):
    """字体文件是否真的能用。

    pygame 对损坏文件不会在构造时报错，只有真正渲染时才抛异常，所以这里额外
    检查"中"字的字形度量与渲染结果，避免坏字体被选中后界面全是方块。
    """
    try:
        font = pygame.font.Font(path, 16)
        metrics = font.metrics("中")
        if not metrics or metrics[0] is None:     # 缺字形说明文件不可用
            return False
        font.render("中", True, (255, 255, 255))
        return True
    except Exception:
        return False


def _find_bundled_font():
    """`src/font/` 里随项目分发的字体；目录不存在或没有可用字体时返回 None。"""
    if not os.path.isdir(FONT_DIR):
        return None
    try:
        names = sorted(os.listdir(FONT_DIR))
    except OSError:
        return None
    for name in names:
        if not name.lower().endswith(BUNDLED_FONT_EXT):
            continue
        path = os.path.join(FONT_DIR, name)
        if _usable_font(path):
            return path
        log.debug("内置字体不可用，已跳过: %s", path)
    return None


def _find_cjk_font():
    bundled = _find_bundled_font()
    if bundled:
        return bundled
    for path in FONT_FILES:
        if os.path.exists(path):
            try:
                pygame.font.Font(path, 16)      # 能打开才算数
                return path
            except Exception:
                continue
    for name in ("microsoftyahei", "msyh", "simhei", "dengxian", "simsun",
                 "notosanscjksc", "pingfangsc", "heiti"):
        try:
            p = pygame.font.match_font(name)
        except Exception:
            p = None
        if p:
            return p
    return None


def init():
    """探测中文字体并写入模块状态，返回 `(CJK_FONT, CN)`。"""
    global CJK_FONT, CN
    CJK_FONT = _find_cjk_font()
    CN = CJK_FONT is not None
    log.debug("中文字体: %s (CN=%s)", CJK_FONT, CN)
    return CJK_FONT, CN


def get_font(size, bold=False):
    key = (size, bold)
    f = _FONT_CACHE.get(key)
    if f is None:
        f = None
        for path in (CJK_FONT, None):          # None = pygame 内置字体，永远可用
            try:
                f = pygame.font.Font(path, size)
                break
            except Exception:
                f = None
        if f is None:
            f = pygame.font.Font(None, size)
        try:
            f.set_bold(bold)
        except Exception:
            pass
        _FONT_CACHE[key] = f
    return f


def T(cn_text, en_text):
    return cn_text if CN else en_text
