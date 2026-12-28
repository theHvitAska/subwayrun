# -*- coding: utf-8 -*-
"""命令行入口：默认启动游戏，另外提供 `--check` / `--version` / `--log-level`。

设计约定
--------
- **不带参数时行为与重构前完全一致**：直接 `Game().run()`；
- `--check` 只做自检、不启动游戏、不打开窗口、不写用户存档；
- 启动失败（没有显示设备等）给出可读提示与退出码，而不是裸 traceback；
- 无论正常退出还是异常退出，都保证 `pygame.quit()` 被调用。

退出码：0 正常 / 1 自检有失败项 / 2 启动失败 / 130 被 Ctrl-C 中断。
"""

import argparse
import logging
import sys

from . import __version__
from .log import configure

EXIT_OK = 0
EXIT_CHECK_FAILED = 1
EXIT_START_FAILED = 2
EXIT_INTERRUPTED = 130


def build_parser():
    parser = argparse.ArgumentParser(
        prog="subway_run_3d",
        description="3D 地铁跑酷（纯 Python + pygame 手写软件 3D 渲染）")
    parser.add_argument("--version", action="store_true",
                        help="打印版本并退出")
    parser.add_argument("--check", action="store_true",
                        help="运行环境与不变量自检后退出（不启动游戏、不打开窗口）")
    parser.add_argument("--log-level", choices=("DEBUG", "INFO", "WARNING", "ERROR"),
                        help="日志级别（默认 WARNING，也可用环境变量 SUBWAYRUN_LOG_LEVEL）")
    return parser


def _run_game():
    import pygame
    from .game import Game
    try:
        Game().run()
        return EXIT_OK
    except KeyboardInterrupt:
        print("\n已中断，退出游戏。", file=sys.stderr)
        return EXIT_INTERRUPTED
    except pygame.error as exc:
        print("启动失败：%s" % exc, file=sys.stderr)
        print("提示：确认有可用显示设备；无显示环境可设置 "
              "SDL_VIDEODRIVER=dummy 做离屏运行。", file=sys.stderr)
        return EXIT_START_FAILED
    finally:
        try:
            pygame.quit()
        except Exception:
            pass


def main(argv=None):
    """命令行主入口，返回进程退出码。"""
    args = build_parser().parse_args(argv)
    if args.log_level:
        configure(level=getattr(logging, args.log_level))

    if args.version:
        print("subway-run-3d %s" % __version__)
        return EXIT_OK
    if args.check:
        from . import selfcheck
        return selfcheck.run()
    return _run_game()


if __name__ == "__main__":
    raise SystemExit(main())
