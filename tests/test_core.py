# -*- coding: utf-8 -*-
"""基础层测试：常量、地形、数学工具、状态容器与实体。"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _support  # noqa: E402,F401

from subwayrun import config, mathutil, terrain  # noqa: E402
from subwayrun.entities import Coin, Obstacle, Pickup, Player, Ramp  # noqa: E402
from subwayrun.state import World  # noqa: E402


class ConfigTest(unittest.TestCase):
    def test_lanes(self):
        self.assertEqual(len(config.LANES), 3)
        self.assertEqual(list(config.LANES), sorted(config.LANES))
        for x in config.LANES:
            self.assertLess(abs(x), config.TRACK_HALF)

    def test_power_tables_consistent(self):
        keys = set(config.POWER_TIME)
        self.assertEqual(keys, set(config.PICKUP_COLOR))
        self.assertEqual(keys, set(config.PICKUP_NAME))
        for v in config.POWER_TIME.values():
            self.assertGreater(v, 0.0)

    def test_ramp_matches_roof(self):
        self.assertAlmostEqual(config.RAMP_H, config.TRAIN_ROOF, places=9)

    def test_ranges(self):
        self.assertLess(config.FOG_START, config.FOG_END)
        self.assertLess(config.SPEED_BASE, config.SPEED_MAX)
        self.assertGreater(config.MAX_SLOPE, 0.0)
        self.assertLess(config.MAX_SLOPE, 0.5)
        self.assertGreater(config.MAX_MESH_TRIS, 0)
        self.assertTrue(config.MODEL_SLOTS)

    def test_base_dir_points_to_project(self):
        # src/ 布局下包在 src/subwayrun，扁平布局下在根目录；两种都要能定位项目根
        flat = os.path.join(config.BASE_DIR, "subwayrun")
        src = os.path.join(config.BASE_DIR, "src", "subwayrun")
        self.assertTrue(os.path.isdir(flat) or os.path.isdir(src))
        self.assertTrue(os.path.isdir(os.path.join(config.BASE_DIR, "docs")))


class TerrainTest(unittest.TestCase):
    def test_deterministic(self):
        self.assertEqual(terrain.track_y(123.456), terrain.track_y(123.456))

    def test_continuous(self):
        prev = terrain.track_y(0.0)
        worst = 0.0
        s = 0.0
        while s < 5000.0:
            cur = terrain.track_y(s + 0.5)
            worst = max(worst, abs(cur - prev))
            prev = cur
            s += 0.5
        self.assertLess(worst, 0.2)

    def test_slope_matches_derivative(self):
        for s in (0.0, 37.5, 250.0, 1024.0):
            numeric = (terrain.track_y(s + 1e-3) - terrain.track_y(s - 1e-3)) / 2e-3
            self.assertAlmostEqual(terrain.track_slope(s), numeric, places=3)

    def test_slope_bounded(self):
        s = 0.0
        while s < 4000.0:
            self.assertLessEqual(abs(terrain.track_slope(s)), config.MAX_SLOPE + 1e-6)
            s += 0.25


class MathUtilTest(unittest.TestCase):
    def test_clamp(self):
        self.assertEqual(mathutil.clamp(-1, 0, 2), 0)
        self.assertEqual(mathutil.clamp(3, 0, 2), 2)
        self.assertEqual(mathutil.clamp(1, 0, 2), 1)

    def test_mix(self):
        self.assertEqual(mathutil.mix((0, 0, 0), (255, 255, 255), 0.0), (0, 0, 0))
        self.assertEqual(mathutil.mix((0, 0, 0), (255, 255, 255), 1.0), (255, 255, 255))
        self.assertEqual(mathutil.mix((0, 0, 0), (100, 100, 100), 5.0), (100, 100, 100))

    def test_clip_near_keeps_visible_polygon(self):
        poly = [(0, 0, 5), (1, 0, 5), (1, 1, 5), (0, 1, 5)]
        self.assertEqual(mathutil.clip_near(poly), poly)

    def test_clip_near_cuts_behind_camera(self):
        poly = [(0, 0, 5), (1, 0, -5), (1, 1, 5), (0, 1, 5)]
        out = mathutil.clip_near(poly)
        self.assertGreaterEqual(len(out), 3)
        for p in out:
            self.assertGreaterEqual(p[2], config.NEAR - 1e-9)


class WorldStateTest(unittest.TestCase):
    def test_defaults(self):
        w = World()
        self.assertEqual(w.state, "menu")
        self.assertEqual(w.travel, 0.0)
        self.assertEqual(w.coins, 0)
        self.assertEqual(w.obstacles, [])
        self.assertEqual(set(w.power), set(config.POWER_TIME))
        self.assertTrue(all(v == 0.0 for v in w.power.values()))

    def test_reset_keeps_persistent_fields(self):
        w = World()
        w.best = 999
        w.tutorial_done = True
        w.travel = 500.0
        w.coins = 12
        w.reset()
        self.assertEqual(w.travel, 0.0)
        self.assertEqual(w.coins, 0)
        self.assertEqual(w.best, 999)
        self.assertTrue(w.tutorial_done)

    def test_multiplier(self):
        w = World()
        self.assertEqual(w.multiplier, 1)
        w.combo = config.COMBO_STEP
        self.assertEqual(w.multiplier, 2)
        w.combo = config.COMBO_STEP * config.COMBO_MAX
        self.assertEqual(w.multiplier, 1 + config.COMBO_MAX)
        w.combo = config.COMBO_STEP * 100
        self.assertEqual(w.multiplier, 1 + config.COMBO_MAX)
        w.power["x2"] = 1.0
        self.assertEqual(w.multiplier, (1 + config.COMBO_MAX) * 2)

    def test_current_score_formula(self):
        w = World()
        w.dist = 120.9
        w.coins = 3
        self.assertEqual(w.current_score, 120 * 1 + 3 * 10 * 1)
        w.power["x2"] = 1.0
        self.assertEqual(w.current_score, (120 + 30) * 2)


class EntityTest(unittest.TestCase):
    def test_obstacle_defaults(self):
        ob = Obstacle("train", 0.0, 0.12, 100.0, 2.06, 2.5, 8.0)
        self.assertFalse(ob.walkable)
        self.assertFalse(ob.moving)
        self.assertEqual(ob.move_speed, 0.0)

    def test_ramp_uses_lane_x(self):
        rp = Ramp(0, 100.0)
        self.assertEqual(rp.x, config.LANES[0])
        self.assertEqual(rp.length, config.RAMP_LEN)

    def test_coin_and_pickup_spin_range(self):
        for _ in range(20):
            self.assertTrue(0.0 <= Coin(0.0, 1.0, 10.0).spin <= 6.28)
            self.assertTrue(0.0 <= Pickup("magnet", 0.0, 10.0).spin <= 6.28)

    def test_player_lane_clamped(self):
        p = Player()
        for _ in range(5):
            p.move(-1)
        self.assertEqual(p.lane, 0)
        for _ in range(5):
            p.move(1)
        self.assertEqual(p.lane, 2)
        self.assertEqual(p.target_x, config.LANES[2])

    def test_player_height(self):
        p = Player()
        self.assertEqual(p.height, config.PLAYER_H)
        p.roll()
        self.assertEqual(p.height, config.ROLL_H)

    def test_jump_uses_support_surface(self):
        p = Player()
        p.ground = 2.47
        p.y = 2.47
        p.jump()
        self.assertAlmostEqual(p.y, 2.47 + 0.02, places=6)
        self.assertEqual(p.vy, config.JUMP_V)

    def test_jump_ignored_in_air(self):
        p = Player()
        p.ground = 0.0
        p.y = 1.5
        p.jump()
        self.assertEqual(p.vy, 0.0)

    def test_roll_in_air_dives(self):
        p = Player()
        p.ground = 0.0
        p.y = 1.5
        p.vy = 2.0
        p.roll()
        self.assertLessEqual(p.vy, -config.JUMP_V * 1.4)
        self.assertEqual(p.rolling, config.ROLL_TIME)

    def test_player_follows_ground(self):
        p = Player()
        p.update(1 / 60.0, 20.0, False, 0.5)
        self.assertLessEqual(p.y, 0.5)
        self.assertGreaterEqual(p.y, 0.0)


if __name__ == "__main__":
    unittest.main()
