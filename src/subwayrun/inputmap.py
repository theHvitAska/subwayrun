# -*- coding: utf-8 -*-
"""输入适配层：把 pygame 事件翻译成状态迁移与玩家动作。

`handle_event()` 返回 `False` 表示应当退出主循环（ESC / 关窗口）。
除按键外不做任何轮询；状态迁移只写 `World.state` 与玩家动作字段，
跨模块副作用（音效、存档）走 `Services`，开局与导入通过回调注入。
"""

import pygame

from . import effects
from .fonts import T


def handle_event(e, w, svc, start, import_model):
    """处理一个事件。返回 False = 退出。"""
    if e.type == pygame.QUIT:
        return False
    if e.type != pygame.KEYDOWN:
        return True
    k = e.key

    if k == pygame.K_ESCAPE:
        return False
    if k == pygame.K_F2:
        import_model()
        return True
    if k == pygame.K_m:
        on = svc.toggle_sound()
        w.toast = T("音效已开启", "Sound on") if on else T("音效已关闭", "Sound off")
        w.toast_t = 1.5
        return True

    if w.state == "menu":
        if k in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_UP, pygame.K_w):
            start()
    elif w.state == "playing":
        if k in (pygame.K_LEFT, pygame.K_a):
            w.player.move(-1)
        elif k in (pygame.K_RIGHT, pygame.K_d):
            w.player.move(1)
        elif k in (pygame.K_UP, pygame.K_w, pygame.K_SPACE):
            w.player.jump()
            svc.play("jump")
        elif k in (pygame.K_DOWN, pygame.K_s):
            w.player.roll()
            svc.play("roll")
            effects.roll_dust(w)      # 下滑扬尘：贴地、向两侧散开
        elif k == pygame.K_p:
            w.state = "paused"
    elif w.state == "paused":
        if k == pygame.K_p:
            w.state = "playing"
        elif k == pygame.K_r:
            start()
    elif w.state == "dead":
        if w.dead_t > 0.35 and k in (pygame.K_r, pygame.K_SPACE, pygame.K_RETURN):
            start()
    return True
