# -*- coding: utf-8 -*-
"""HUD、菜单、暂停与结算界面。

`Hud` 只读 `World`（分数、道具计时、提示等），不修改任何玩法状态；
它自己持有字体与三张常驻图层（菜单遮罩、暂停遮罩、闪光层）。
"""

import math

import pygame

from conf.config import (C_GOLD, C_GOLD2, HEIGHT, PICKUP_COLOR, POWER_TIME,
                     SPEED_BASE, SPEED_MAX, WIDTH)
from .fonts import T, get_font
from .mathutil import clamp, mix


class Hud:
    def __init__(self):
        self.overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.overlay.fill((6, 9, 16, 205))
        self.pause_overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.pause_overlay.fill((6, 9, 16, 130))
        self.flash_surf = pygame.Surface((WIDTH, HEIGHT))
        self.flash_surf.fill((255, 226, 140))

        self.f_score = get_font(44, True)
        self.f_label = get_font(19)
        self.f_mid = get_font(28, True)
        self.f_big = get_font(74, True)
        self.f_small = get_font(22)

    # ---- 基础文字 ----
    def text(self, screen, txt, font, color, pos, anchor="topleft", shadow=True):
        img = font.render(txt, True, color)
        rect = img.get_rect()
        setattr(rect, anchor, pos)
        if shadow:
            sh = font.render(txt, True, (0, 0, 0))
            screen.blit(sh, (rect.x + 2, rect.y + 2))
        screen.blit(img, rect)
        return rect

    # ---- 分发 ----
    def draw(self, screen, w, sound_on, models, model_notes):
        if w.state == "menu":
            self.draw_menu(screen, w, models, model_notes)
            return
        if w.state == "dead":
            self.draw_gameover(screen, w)
            return

        score = w.score
        mult = w.multiplier

        self.text(screen, T("分数", "SCORE"), self.f_label, (128, 148, 184), (36, 24))
        self.text(screen, f"{score:06d}", self.f_score, (245, 250, 255), (32, 44))
        self.text(screen, T("最高", "BEST") + f"  {w.best}", self.f_label,
                  (128, 148, 184), (36, 104))
        if mult > 1:
            pulse = 0.5 + 0.5 * math.sin(w.time * 5.0)
            col = mix((255, 190, 80), (255, 246, 190), pulse)
            self.text(screen, f"x{mult}", self.f_mid, col, (232, 30))
        if w.combo > 0:
            self.text(screen, T("连击", "COMBO") + f"  {w.combo}", self.f_label,
                      (196, 172, 120), (36, 132))
        if w.on_train:
            self.text(screen, T("车顶上", "ON THE ROOF"), self.f_label,
                      (132, 224, 196), (36, 158))

        # 金币
        cx = WIDTH - 132
        pygame.draw.circle(screen, (168, 118, 18), (cx, 53), 16)
        pygame.draw.circle(screen, C_GOLD, (cx, 52), 15)
        pygame.draw.circle(screen, C_GOLD2, (cx, 52), 7)
        self.text(screen, str(w.coins), self.f_mid, (255, 240, 190), (cx + 28, 34))

        # 道具倒计时
        py = 86
        for k in ("magnet", "board", "x2", "jetpack"):
            left = w.power[k]
            if left <= 0.0:
                continue
            col = PICKUP_COLOR[k]
            pygame.draw.circle(screen, tuple(int(v * 0.45) for v in col), (cx + 2, py + 8), 11)
            pygame.draw.circle(screen, col, (cx + 2, py + 8), 9)
            label = {"magnet": "M", "board": "B", "x2": "2", "jetpack": "J"}[k]
            self.text(screen, label, self.f_label, (18, 22, 30), (cx + 2, py + 8),
                      "center", shadow=False)
            ratio = clamp(left / POWER_TIME[k], 0.0, 1.0)
            pygame.draw.rect(screen, (32, 40, 54), (cx + 20, py + 3, 74, 9), border_radius=4)
            pygame.draw.rect(screen, col, (cx + 20, py + 3, int(74 * ratio), 9), border_radius=4)
            py += 27

        # 首次运行的操作提示
        if w.hint_t > 0.0 and w.hint:
            a = min(1.0, w.hint_t / 0.8)
            panel = pygame.Surface((440, 46), pygame.SRCALPHA)
            panel.fill((8, 12, 20, int(170 * a)))
            screen.blit(panel, (WIDTH // 2 - 220, HEIGHT - 116))
            self.text(screen, w.hint, self.f_small, mix((90, 100, 120), (240, 246, 255), a),
                      (WIDTH // 2, HEIGHT - 104), "center")

        # 速度条
        bx, by = 36, HEIGHT - 46
        pygame.draw.rect(screen, (36, 44, 62), (bx, by, 180, 8), border_radius=4)
        wd = int(180 * clamp((w.speed - SPEED_BASE) / (SPEED_MAX - SPEED_BASE), 0, 1))
        if wd > 2:
            pygame.draw.rect(screen, (92, 200, 240), (bx, by, wd, 8), border_radius=4)
        self.text(screen, f"{w.speed * 3.6:.0f} km/h", self.f_label, (120, 140, 176),
                  (bx + 190, by - 8))
        self.text(screen, T("音效 M:", "SOUND M:") + ("ON" if sound_on else "OFF"),
                  self.f_label, (110, 130, 160) if sound_on else (150, 96, 96),
                  (WIDTH - 132, by - 8))

        if w.toast_t > 0.0 and w.toast:
            a = min(1.0, w.toast_t / 0.6)
            self.text(screen, w.toast, self.f_label,
                      mix((70, 76, 92), (216, 236, 226), a),
                      (WIDTH // 2, 140), "center")

        if w.state == "paused":
            screen.blit(self.pause_overlay, (0, 0))
            self.text(screen, T("暂停中", "PAUSED"), self.f_big, (230, 240, 255),
                      (WIDTH // 2, HEIGHT // 2), "center")
            self.text(screen, T("按 P 继续", "press P to resume"), self.f_small,
                      (150, 168, 200), (WIDTH // 2, HEIGHT // 2 + 58), "center")
            self.text(screen, T("道具：磁铁吸币 · 滑板免撞一次 · 双倍分 · 喷气背包",
                                "Magnet · Hoverboard · 2X score · Jetpack"), self.f_small,
                      (120, 142, 176), (WIDTH // 2, HEIGHT // 2 + 104), "center")

    # ---- 菜单 ----
    def draw_menu(self, screen, w, models, model_notes):
        screen.blit(self.overlay, (0, 0))
        cy = HEIGHT // 2 - 40
        self.text(screen, T("地 铁 跑 酷", "SUBWAY  RUN"), self.f_big, (255, 255, 255),
                  (WIDTH // 2, cy - 150), "center")
        self.text(screen, T("3D · Python 纯手写渲染 · 无尽跑酷", "3D endless runner · pure Python"),
                  self.f_small, (126, 194, 232), (WIDTH // 2, cy - 78), "center")

        pulse = 0.6 + 0.4 * math.sin(w.time * 3.4)
        col = mix((90, 110, 150), (255, 236, 170), pulse)
        self.text(screen, T("按 空格 开始", "PRESS  SPACE  TO  START"), self.f_mid, col,
                  (WIDTH // 2, cy + 150), "center")

        hint = T("← → 换道     ↑ 跳跃     ↓ 翻滚     P 暂停     M 音效     F2 导入模型",
                 "A/D  lanes     SPACE  jump     S  roll     P  pause     M  sound     F2  import")
        self.text(screen, hint, self.f_small, (146, 164, 198), (WIDTH // 2, cy + 208), "center")
        self.text(screen, T("最高分 " + str(w.best), "BEST  " + str(w.best)), self.f_label,
                  (110, 128, 164), (WIDTH // 2, cy + 252), "center")

        if model_notes:
            self.text(screen, T("自定义模型：" if models else "模型加载失败：",
                                "MODELS  " if models else "MODEL ERROR  ")
                      + "  ".join(model_notes),
                      self.f_label, (96, 158, 138) if models else (196, 108, 96),
                      (WIDTH // 2, cy + 294), "center")

    # ---- 结算 ----
    def draw_gameover(self, screen, w):
        a = int(min(1.0, w.dead_t * 3.2) * 200)
        ov = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        ov.fill((8, 10, 18, a))
        screen.blit(ov, (0, 0))
        cy = HEIGHT // 2
        self.text(screen, T("撞 上 了 !", "CRASHED!"), self.f_big, (255, 118, 108),
                  (WIDTH // 2, cy - 120), "center")
        self.text(screen, T("本次得分", "SCORE") + f"   {w.score}", self.f_mid,
                  (240, 246, 255), (WIDTH // 2, cy - 30), "center")
        if w.new_record:
            pulse = 0.5 + 0.5 * math.sin(w.time * 6.0)
            self.text(screen, T("★ 新 纪 录 ★", "* NEW  RECORD *"), self.f_small,
                      mix((255, 200, 80), (255, 255, 220), pulse),
                      (WIDTH // 2, cy + 68), "center")
        self.text(screen, T("金币", "COINS") + f"   {w.coins}        " +
                  T("最高", "BEST") + f"   {w.best}",
                  self.f_small, (150, 170, 205), (WIDTH // 2, cy + 28), "center")
        if w.dead_t > 0.35:
            pulse = 0.5 + 0.5 * math.sin(w.time * 4.5)
            col = mix((100, 120, 160), (255, 236, 170), pulse)
            self.text(screen, T("按 R 重新开始", "PRESS  R  TO  RETRY"), self.f_mid, col,
                      (WIDTH // 2, cy + 116), "center")

    # ---- 全屏闪光 ----
    def draw_flash(self, screen, flash):
        a = int(52 * flash)
        if a <= 0:
            return
        self.flash_surf.set_alpha(a)
        screen.blit(self.flash_surf, (0, 0))
