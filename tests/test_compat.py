# -*- coding: utf-8 -*-
"""兼容层测试：`subway_run_3d` 入口与 `Game` 旧接口。"""

import importlib.util
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _support  # noqa: E402,F401
from _support import tmp_file  # noqa: E402

import pygame  # noqa: E402

import subway_run_3d as gm  # noqa: E402
import subwayrun  # noqa: E402

OLD_SNAPSHOT = os.path.join(_support.ROOT, "audit", "refactor", "_old_game_snapshot.py")


class SandboxGame(gm.Game):
    """把存档重定向到临时文件，避免污染用户存档。"""

    def _best_path(self):
        return tmp_file("compat_save.json")


class ShimTest(unittest.TestCase):
    def test_entry_symbols(self):
        for name in ("Game", "main", "Renderer", "Camera", "Player", "Obstacle",
                     "Coin", "Pickup", "Ramp", "Mesh", "SoundBank", "World",
                     "load_obj", "load_models", "track_y", "track_slope",
                     "clamp", "mix", "clip_near", "get_font", "T",
                     "BASE_DIR", "WIDTH", "HEIGHT", "FPS", "LANES", "POWER_TIME",
                     "MAX_MESH_TRIS", "TRAIN_ROOF", "RAMP_LEN"):
            self.assertTrue(hasattr(gm, name), "缺少符号 %s" % name)

    def test_stdlib_attributes(self):
        for name in ("pygame", "math", "os", "random", "sys", "json"):
            self.assertTrue(hasattr(gm, name))

    def test_private_fallback(self):
        self.assertTrue(hasattr(gm, "_BOX_FACES"))
        self.assertTrue(hasattr(gm, "_load_mtl"))
        self.assertTrue(hasattr(gm, "_find_cjk_font"))

    def test_unknown_attribute_raises(self):
        with self.assertRaises(AttributeError):
            gm.__getattr__("definitely_not_here")

    def test_dynamic_font_state(self):
        from subwayrun import fonts
        fonts.init()
        self.assertEqual(gm.CJK_FONT, fonts.CJK_FONT)
        self.assertEqual(gm.CN, fonts.CN)

    def test_all_old_symbols_available(self):
        if not os.path.exists(OLD_SNAPSHOT):
            self.skipTest("找不到重构前快照 %s" % OLD_SNAPSHOT)
        spec = importlib.util.spec_from_file_location("_old_snapshot", OLD_SNAPSHOT)
        old = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(old)
        missing = [n for n in dir(old) if not n.startswith("__") and not hasattr(gm, n)]
        self.assertEqual(missing, [])


class PackageTest(unittest.TestCase):
    def test_lazy_exports(self):
        self.assertIs(subwayrun.Game, gm.Game)
        self.assertTrue(callable(subwayrun.main))

    def test_version(self):
        self.assertRegex(subwayrun.__version__, r"^\d+\.\d+\.\d+$")

    def test_unknown_package_attribute(self):
        with self.assertRaises(AttributeError):
            subwayrun.__getattr__("nope")


class GameCompatTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.game = SandboxGame()

    def test_legacy_fields(self):
        g = self.game
        for name in ("state", "travel", "dist", "speed", "coins", "score",
                     "obstacles", "coin_list", "particles", "pickups", "ramps",
                     "power", "invuln", "combo", "combo_t", "hint", "hint_t",
                     "hint_stage", "player", "best", "tutorial_done", "toast",
                     "toast_t", "flash", "shake", "cam_x", "cam_roll", "cam_pitch",
                     "dead_t", "time", "on_train", "new_record", "next_spawn",
                     "next_boarding", "sound_on", "overlay", "pause_overlay",
                     "flash_surf", "f_score", "f_label", "f_mid", "f_big",
                     "f_small", "multiplier", "current_score", "models",
                     "model_notes"):
            self.assertTrue(hasattr(g, name), "缺少字段 %s" % name)

    def test_legacy_methods(self):
        g = self.game
        for name in ("reset", "start", "update", "draw", "handle_event", "run",
                     "surface_y", "spawn_pattern", "spawn_boarding", "add_train",
                     "add_barrier", "add_bar", "coin_line", "coin_arc", "scroll",
                     "_free_lanes", "_ensure_lane_open", "_check_collisions",
                     "_apply_power", "_die", "_burst", "_update_particles",
                     "_update_camera", "_train_lift", "_gquad", "_wquad",
                     "_soft_shadow", "_make_background", "_draw_ground",
                     "_draw_walls", "_draw_ramps", "_draw_coins", "_draw_pickups",
                     "_draw_obstacles", "_draw_train", "_draw_shadow",
                     "_draw_power_visuals", "_draw_player", "_draw_particles",
                     "_draw_flash", "_draw_hud", "_draw_menu", "_draw_gameover",
                     "_text", "_import_model", "_best_path", "_load_save",
                     "_load_best", "_save_best"):
            self.assertTrue(callable(getattr(g, name, None)), "缺少方法 %s" % name)

    def test_field_delegation_is_writable(self):
        g = self.game
        g.travel = 42.0
        self.assertEqual(g.world.travel, 42.0)
        self.assertEqual(g.travel, 42.0)
        g.sound_on = False
        self.assertFalse(g.sound.enabled)
        g.sound_on = True
        self.assertTrue(g.sound.enabled)

    def test_score_properties(self):
        g = self.game
        g.world.dist = 100.0
        g.world.coins = 2
        g.world.combo = 0
        g.world.power["x2"] = 0.0
        self.assertEqual(g.multiplier, 1)
        self.assertEqual(g.current_score, 120)

    def test_run_cycle(self):
        g = self.game
        g.reset()
        self.assertEqual(g.state, "menu")
        g.start()
        self.assertEqual(g.state, "playing")
        for _ in range(30):
            g.update(1 / 60.0)
        g.draw()
        self.assertGreater(len(g.renderer.faces), 0)

    def test_events(self):
        g = self.game
        g.start()
        self.assertTrue(g.handle_event(pygame.event.Event(
            pygame.KEYDOWN, key=pygame.K_LEFT)))
        self.assertEqual(g.player.lane, 0)
        self.assertTrue(g.handle_event(pygame.event.Event(
            pygame.KEYDOWN, key=pygame.K_p)))
        self.assertEqual(g.state, "paused")
        self.assertFalse(g.handle_event(pygame.event.Event(
            pygame.KEYDOWN, key=pygame.K_ESCAPE)))
        self.assertFalse(g.handle_event(pygame.event.Event(pygame.QUIT)))
        self.assertTrue(g.handle_event(pygame.event.Event(pygame.KEYUP, key=pygame.K_a)))

    def test_save_helpers(self):
        g = self.game
        self.assertEqual(g._best_path(), tmp_file("compat_save.json"))
        g.world.best = 77
        g._save_best()
        self.assertEqual(g._load_best(), 77)
        best, sound, tutorial = g._load_save()
        self.assertEqual(best, 77)
        self.assertIsInstance(sound, bool)
        self.assertIsInstance(tutorial, bool)


if __name__ == "__main__":
    unittest.main()
