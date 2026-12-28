# -*- coding: utf-8 -*-
"""聚合根：把各模块装配成一个可运行的程序。

`Game` 只做四件事：
1. 初始化 pygame 与各个子系统（渲染器、HUD、模型、音效、存档）；
2. 持有唯一的 `World` 状态与 `Services` 副作用出口；
3. 提供主循环（事件 → 更新 → 绘制 → 翻转）；
4. **兼容层**：把单文件版本 `Game` 的字段与方法转发到新模块，
   让 `import subway_run_3d` 的旧代码与脚本无需改动。

玩法规则一律不在本文件里实现，具体见 `simulation` / `collision` / `worldgen`。
"""

import os

import pygame

from . import (advance, collision, effects, fonts, importer, inputmap, models,
               powerups, scene, simulation, storage, worldgen)
from .audio import SoundBank
from .config import BASE_DIR, FPS, HEIGHT, WIDTH
from .hud import Hud
from .log import get_logger, note
from .renderer import Renderer
from .services import Services
from .state import World

log = get_logger(__name__)

# 需要转发到 World 的字段（与 World.__slots__ 一致）
_WORLD_FIELDS = tuple(World.__slots__)
# 需要转发到 Hud 的字段
_HUD_FIELDS = ("overlay", "pause_overlay", "flash_surf",
               "f_score", "f_label", "f_mid", "f_big", "f_small")


def _delegate(owner, name):
    """生成一个转发属性：读写 `self.<owner>.<name>`。"""

    def getter(self):
        return getattr(getattr(self, owner), name)

    def setter(self, value):
        setattr(getattr(self, owner), name, value)

    return property(getter, setter, doc="兼容属性：转发到 %s.%s" % (owner, name))


class Game:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption("3D 地铁跑酷 · Python 复刻")
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        self.clock = pygame.time.Clock()

        fonts.init()

        self.renderer = Renderer(self.screen)
        self.cam = self.renderer.cam
        self.bg = scene.make_background()
        self.hud = Hud()

        self.models, self.model_notes = models.load_models(
            os.path.join(BASE_DIR, "models"))
        for text in self.model_notes:
            note("models", text)

        data = storage.load(self._best_path())
        self.sound = SoundBank(data.sound_on)
        self.services = Services(self.sound, self._persist)

        self.world = World()
        self.world.best = data.best
        self.world.tutorial_done = data.tutorial_done
        self.running = True

    # ---------------- 存档 ----------------
    def _best_path(self):
        return storage.default_path()

    def _load_save(self):
        d = storage.load(self._best_path())
        return d.best, d.sound_on, d.tutorial_done

    def _load_best(self):
        return self._load_save()[0]

    def _save_best(self):
        storage.save(
            storage.SaveData(self.world.best, self.sound.enabled,
                             self.world.tutorial_done),
            self._best_path())

    def _persist(self):
        """`Services` 的存档回调。"""
        self._save_best()

    # ---------------- 主流程 ----------------
    def reset(self):
        self.world.reset()

    def start(self):
        advance.start_run(self.world)

    def update(self, dt):
        simulation.update(self.world, self.cam, self.services, dt)

    def draw(self):
        screen = self.screen
        # 天空随相机俯仰上下滑动，让光带始终落在地平线上
        scene.draw_background(screen, self.bg, self.world.cam_pitch)

        r = self.renderer
        r.begin()
        scene.draw_world(r, self.world, self.models)
        r.flush()

        effects.draw_particles(screen, self.cam, self.world)
        if self.world.flash > 0.0:
            self.hud.draw_flash(screen, self.world.flash)
        self.hud.draw(screen, self.world, self.sound.enabled,
                      self.models, self.model_notes)

    def handle_event(self, e):
        return inputmap.handle_event(e, self.world, self.services,
                                     self.start, self._import_model)

    def run(self):
        try:
            while self.running:
                dt = min(self.clock.tick(FPS) / 1000.0, 1.0 / 30.0)
                for e in pygame.event.get():
                    if not self.handle_event(e):
                        self.running = False
                        break
                if not self.running:
                    break
                self.update(dt)
                self.draw()
                pygame.display.flip()
        finally:
            # 正常退出与异常退出都要释放 SDL 资源，避免窗口/音频句柄泄漏
            pygame.quit()

    # ---------------- 运行时导入模型 ----------------
    def _import_model(self):
        """弹系统文件对话框选一个 .obj，按文件名决定替换哪个槽位。"""
        path, err = importer.choose_obj_file()
        if err:
            self.world.toast = fonts.T("无法打开文件对话框：", "dialog failed: ") + err
            self.world.toast_t = 4.0
            return
        if not path:
            return
        _ok, cn, en = importer.import_model_file(path, self.models)
        self.world.toast = fonts.T(cn, en)
        self.world.toast_t = 4.0
        note("models", self.world.toast)

    # ---------------- 兼容层：字段转发 ----------------
    @property
    def multiplier(self):
        return self.world.multiplier

    @property
    def current_score(self):
        return self.world.current_score

    @property
    def sound_on(self):
        return self.sound.enabled

    @sound_on.setter
    def sound_on(self, value):
        self.sound.enabled = bool(value)

    # ---------------- 兼容层：方法转发 ----------------
    def surface_y(self, s, x, current_y=0.0):
        return collision.surface_y(self.world, s, x, current_y)

    def spawn_pattern(self, s):
        worldgen.spawn_pattern(self.world, s)

    def spawn_boarding(self, s):
        worldgen.spawn_boarding(self.world, s)

    def add_train(self, lane, s):
        worldgen.add_train(self.world, lane, s)

    def add_barrier(self, lane, s):
        worldgen.add_barrier(self.world, lane, s)

    def add_bar(self, lane, s):
        worldgen.add_bar(self.world, lane, s)

    def coin_line(self, lane, s, n):
        worldgen.coin_line(self.world, lane, s, n)

    def coin_arc(self, lane, s, n):
        worldgen.coin_arc(self.world, lane, s, n)

    def _free_lanes(self, s):
        return worldgen.free_lanes(self.world, s)

    def _ensure_lane_open(self):
        worldgen.ensure_lane_open(self.world)

    def scroll(self, dt):
        advance.advance(self.world, dt)

    def _check_collisions(self, dt):
        collision.check_collisions(self.world, self.services, dt)

    def _apply_power(self, kind):
        powerups.apply(self.world, self.services, kind)

    def _die(self, ob):
        collision.die(self.world, self.services, ob)

    def _burst(self, x, y, z):
        effects.burst(self.world, x, y, z)

    def _update_particles(self, dt):
        effects.update_particles(self.world, dt)

    def _update_camera(self, dt):
        simulation.update_camera(self.world, self.cam, dt)

    def _train_lift(self, s, hz, y0):
        return scene.train_lift(s, hz, y0)

    def _gquad(self, x0, x1, z0, z1, lift=0.0):
        return scene.gquad(self.world.travel, x0, x1, z0, z1, lift)

    def _wquad(self, x, yb, yt, z0, z1):
        return scene.wquad(self.world.travel, x, yb, yt, z0, z1)

    def _soft_shadow(self, r, x, z, hx, hz):
        scene.soft_shadow(r, self.world.travel, x, z, hx, hz)

    def _make_background(self):
        return scene.make_background()

    def _draw_ground(self, r):
        scene.draw_ground(r, self.world)

    def _draw_walls(self, r):
        scene.draw_walls(r, self.world)

    def _draw_ramps(self, r):
        scene.draw_ramps(r, self.world)

    def _draw_coins(self, r):
        scene.draw_coins(r, self.world)

    def _draw_pickups(self, r):
        scene.draw_pickups(r, self.world)

    def _draw_obstacles(self, r):
        scene.draw_obstacles(r, self.world, self.models)

    def _draw_train(self, r, ob, base, z, pitch):
        scene.draw_train(r, ob, base, z, pitch)

    def _draw_shadow(self, r):
        scene.draw_shadow(r, self.world)

    def _draw_power_visuals(self, r):
        scene.draw_power_visuals(r, self.world)

    def _draw_player(self, r):
        scene.draw_player(r, self.world, self.models)

    def _draw_particles(self):
        effects.draw_particles(self.screen, self.cam, self.world)

    def _draw_flash(self):
        self.hud.draw_flash(self.screen, self.world.flash)

    def _draw_hud(self):
        self.hud.draw(self.screen, self.world, self.sound.enabled,
                      self.models, self.model_notes)

    def _draw_menu(self):
        self.hud.draw_menu(self.screen, self.world, self.models, self.model_notes)

    def _draw_gameover(self):
        self.hud.draw_gameover(self.screen, self.world)

    def _text(self, txt, font, color, pos, anchor="topleft", shadow=True):
        return self.hud.text(self.screen, txt, font, color, pos, anchor, shadow)


# 兼容属性：让 `game.travel`、`game.player`、`game.f_score` 等旧字段继续可用
for _name in _WORLD_FIELDS:
    setattr(Game, _name, _delegate("world", _name))
for _name in _HUD_FIELDS:
    setattr(Game, _name, _delegate("hud", _name))
del _name


def main():
    Game().run()
