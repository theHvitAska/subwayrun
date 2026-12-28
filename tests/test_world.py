# -*- coding: utf-8 -*-
"""关卡生成、车道保底与世界推进测试。"""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _support  # noqa: E402,F401
from _support import freeze_spawns, new_world, seeded  # noqa: E402

from subwayrun import advance, config, terrain, worldgen  # noqa: E402
from subwayrun.entities import Obstacle  # noqa: E402
from subwayrun.state import World  # noqa: E402


def trains_blocking(w, s):
    """里程 s 处被列车占用的车道集合。"""
    blocked = set()
    for ob in w.obstacles:
        if ob.kind != "train":
            continue
        if ob.s - ob.sz * 0.5 <= s <= ob.s + ob.sz * 0.5:
            for i, lx in enumerate(config.LANES):
                if abs(ob.x - lx) < 0.4:
                    blocked.add(i)
    return blocked


class SpawnTest(unittest.TestCase):
    def test_spawn_pattern_always_spawns_something(self):
        with seeded(1234):
            for i in range(200):
                w = new_world()
                worldgen.spawn_pattern(w, 100.0 + i)
                self.assertTrue(w.obstacles or w.coin_list or w.pickups)

    def test_trains_stay_on_three_lanes(self):
        with seeded(99):
            w = new_world()
            for i in range(120):
                worldgen.spawn_pattern(w, 100.0 + i * 30.0)
            for ob in w.obstacles:
                self.assertTrue(any(abs(ob.x - lx) < 1e-6 for lx in config.LANES))

    def test_pickup_only_on_free_lane(self):
        with seeded(7):
            for i in range(150):
                w = new_world()
                worldgen.spawn_pattern(w, 200.0)
                for pk in w.pickups:
                    self.assertTrue(any(abs(pk.x - lx) < 1e-6 for lx in config.LANES))

    def test_free_lanes(self):
        w = new_world()
        w.obstacles.append(Obstacle("train", config.LANES[1], 0.12, 100.0, 2.06, 2.5, 8.0))
        self.assertEqual(worldgen.free_lanes(w, 100.0), [0, 2])


class LaneGuaranteeTest(unittest.TestCase):
    def test_removes_farthest_train_when_all_blocked(self):
        w = new_world(travel=0.0)
        for i, lx in enumerate(config.LANES):
            car = Obstacle("train", lx, 0.12, 100.0 + i, 2.06, 2.5, 8.0)
            w.obstacles.append(car)
        worldgen.ensure_lane_open(w)
        self.assertLessEqual(len(trains_blocking(w, 100.0)), 2)

    def test_keeps_walkable_boarding_train(self):
        w = new_world(travel=0.0)
        boarding = Obstacle("train", config.LANES[0], 0.0, 100.0, 2.06, 2.5, 9.0)
        boarding.walkable = True
        w.obstacles.append(boarding)
        for lx in config.LANES[1:]:
            w.obstacles.append(Obstacle("train", lx, 0.12, 101.0, 2.06, 2.5, 8.0))
        worldgen.ensure_lane_open(w)
        self.assertIn(boarding, w.obstacles)
        self.assertLessEqual(len(trains_blocking(w, 100.0)), 2)

    def test_invariant_holds_over_long_generation(self):
        with seeded(20261228):
            w = new_world()
            for i in range(60):
                s = 100.0 + i * 30.0
                worldgen.spawn_pattern(w, s)
                if i % 6 == 0:
                    worldgen.spawn_boarding(w, s + 12.0)
            max_s = max(o.s + o.sz for o in w.obstacles)
            w.travel = 0.0
            while w.travel <= max_s:
                worldgen.ensure_lane_open(w)
                w.travel += 5.0
            s = -6.0
            while s <= max_s:
                self.assertLess(len(trains_blocking(w, s)), 3, "里程 %.1f 处三车道被封" % s)
                s += 3.0


class BoardingTest(unittest.TestCase):
    def test_spawn_boarding_creates_ramp_and_car(self):
        with seeded(7):
            w = new_world()
            worldgen.spawn_boarding(w, 200.0)
        self.assertEqual(len(w.ramps), 1)
        cars = [o for o in w.obstacles if o.walkable]
        self.assertEqual(len(cars), 1)
        rp = w.ramps[0]
        car = cars[0]
        self.assertAlmostEqual(car.s - car.sz * 0.5, rp.s0 + rp.length, places=6)
        expected = 2.5 * math.cos(math.atan(terrain.track_slope(rp.s0 + config.RAMP_LEN)))
        self.assertAlmostEqual(rp.height, expected, places=9)
        self.assertTrue(w.coin_list)

    def test_spawn_boarding_clears_overlapping_objects(self):
        with seeded(11):
            w = new_world()
            w.obstacles.append(Obstacle("train", config.LANES[1], 0.12, 205.0, 2.06, 2.5, 9.0))
            worldgen.spawn_boarding(w, 200.0)
        for ob in w.obstacles:
            self.assertFalse(ob.moving and not ob.walkable)

    def test_start_run_spawns_single_boarding_group(self):
        with seeded(3):
            w = World()
            advance.start_run(w)
        self.assertEqual(w.state, "playing")
        self.assertEqual(len(w.ramps), 1)
        self.assertEqual(len([o for o in w.obstacles if o.walkable]), 1)
        self.assertAlmostEqual(w.next_boarding, 108.0 + config.BOARDING_SPACING, places=6)


class AdvanceTest(unittest.TestCase):
    def test_travel_and_speed(self):
        w = new_world(travel=0.0, dist=0.0, speed=config.SPEED_BASE)
        advance.advance(w, 1.0)
        self.assertAlmostEqual(w.travel, config.SPEED_BASE, places=6)
        self.assertAlmostEqual(w.dist, config.SPEED_BASE, places=6)
        self.assertAlmostEqual(
            w.speed, min(config.SPEED_MAX, config.SPEED_BASE + w.dist * 0.0105), places=9)

    def test_speed_caps_at_max(self):
        w = new_world(travel=0.0, dist=100000.0, speed=config.SPEED_BASE)
        advance.advance(w, 0.016)
        self.assertAlmostEqual(w.speed, config.SPEED_MAX, places=9)

    def test_despawns_passed_objects(self):
        w = freeze_spawns(new_world(travel=200.0, dist=200.0, speed=20.0))
        w.obstacles.append(Obstacle("barrier", 0.0, 0.0, 100.0, 2.0, 0.86, 0.55))
        w.obstacles.append(Obstacle("barrier", 0.0, 0.0, 400.0, 2.0, 0.86, 0.55))
        advance.advance(w, 1 / 60.0)
        self.assertEqual(len(w.obstacles), 1)
        self.assertAlmostEqual(w.obstacles[0].s, 400.0, places=6)

    def test_oncoming_trains_move_towards_player(self):
        w = freeze_spawns(new_world(travel=0.0, dist=0.0, speed=20.0))
        car = Obstacle("train", config.LANES[0], 0.12, 100.0, 2.06, 2.5, 8.0)
        car.moving = True
        car.move_speed = 3.0
        w.obstacles.append(car)
        advance.advance(w, 1.0)
        self.assertAlmostEqual(car.s, 100.0 - 3.0, places=6)

    def test_moving_train_removed_from_boarding_zone(self):
        w = freeze_spawns(new_world(travel=0.0, dist=0.0, speed=20.0))
        worldgen.spawn_boarding(w, 200.0)
        rp = w.ramps[0]
        car = Obstacle("train", rp.x, 0.12, rp.s0 + 5.0, 2.06, 2.5, 8.0)
        car.moving = True
        car.move_speed = 2.0
        w.obstacles.append(car)
        advance.advance(w, 1 / 60.0)
        self.assertNotIn(car, w.obstacles)


if __name__ == "__main__":
    unittest.main()
