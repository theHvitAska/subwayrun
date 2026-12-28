# -*- coding: utf-8 -*-
"""玩法测试：支撑面、碰撞、道具、粒子与单帧模拟。"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _support  # noqa: E402,F401
from _support import (RecordingSound, freeze_spawns, new_world, place_player,  # noqa: E402
                      quiet_services, seeded)

from subwayrun import (advance, collision, config, effects, powerups,  # noqa: E402
                       simulation, worldgen)
from subwayrun.camera import Camera  # noqa: E402
from subwayrun.entities import Coin, Obstacle, Pickup  # noqa: E402
from subwayrun.services import Services  # noqa: E402
from subwayrun.state import World  # noqa: E402


def train_at(w, s, lane=1, walkable=False):
    car = Obstacle("train", config.LANES[lane], 0.12 if not walkable else 0.0,
                   s, 2.06, 2.5, 8.0)
    car.walkable = walkable
    w.obstacles.append(car)
    return car


class SurfaceTest(unittest.TestCase):
    def test_ground_is_zero(self):
        w = new_world()
        self.assertEqual(collision.surface_y(w, 100.0, 0.0, 0.0), 0.0)

    def test_ramp_profile(self):
        with seeded(7):
            w = new_world()
            worldgen.spawn_boarding(w, 200.0)
        rp = w.ramps[0]
        self.assertAlmostEqual(collision.surface_y(w, rp.s0, rp.x, 0.0), 0.0, places=6)
        mid = collision.surface_y(w, rp.s0 + (rp.length - 1.0) * 0.5, rp.x, 0.0)
        self.assertAlmostEqual(mid, rp.height * 0.5, places=6)
        top = collision.surface_y(w, rp.s0 + rp.length - 0.5, rp.x, 0.0)
        self.assertAlmostEqual(top, rp.height, places=6)

    def test_ramp_ignored_outside_lane(self):
        with seeded(7):
            w = new_world()
            worldgen.spawn_boarding(w, 200.0)
        rp = w.ramps[0]
        other = config.LANES[(rp.lane + 1) % 3]
        self.assertEqual(
            collision.surface_y(w, rp.s0 + rp.length - 0.5, other, 0.0), 0.0)

    def test_roof_requires_height(self):
        with seeded(7):
            w = new_world()
            worldgen.spawn_boarding(w, 200.0)
        car = [o for o in w.obstacles if o.walkable][0]
        self.assertEqual(collision.surface_y(w, car.s, car.x, 0.0), 0.0)
        self.assertAlmostEqual(
            collision.surface_y(w, car.s, car.x, config.TRAIN_ROOF),
            car.y0 + config.TRAIN_ROOF, places=9)


class CollisionTest(unittest.TestCase):
    def test_train_kills(self):
        w = new_world(travel=100.0)
        place_player(w)
        train_at(w, 100.0)
        collision.check_collisions(w, quiet_services(), 1 / 60.0)
        self.assertEqual(w.state, "dead")

    def test_other_lane_is_safe(self):
        w = new_world(travel=100.0)
        place_player(w, lane=1)
        train_at(w, 100.0, lane=0)
        collision.check_collisions(w, quiet_services(), 1 / 60.0)
        self.assertEqual(w.state, "playing")

    def test_jump_clears_barrier(self):
        w = new_world(travel=100.0)
        place_player(w, y=1.2)
        w.obstacles.append(Obstacle("barrier", config.LANES[1], 0.0, 100.0, 2.0, 0.86, 0.55))
        collision.check_collisions(w, quiet_services(), 1 / 60.0)
        self.assertEqual(w.state, "playing")

    def test_roll_passes_under_bar(self):
        w = new_world(travel=100.0)
        place_player(w, rolling=0.3)
        w.obstacles.append(Obstacle("bar", config.LANES[1], 1.55, 100.0, 2.0, 1.05, 0.55))
        collision.check_collisions(w, quiet_services(), 1 / 60.0)
        self.assertEqual(w.state, "playing")

    def test_standing_hits_bar(self):
        w = new_world(travel=100.0)
        place_player(w)
        w.obstacles.append(Obstacle("bar", config.LANES[1], 1.55, 100.0, 2.0, 1.05, 0.55))
        collision.check_collisions(w, quiet_services(), 1 / 60.0)
        self.assertEqual(w.state, "dead")

    def test_jetpack_ignores_obstacles(self):
        w = new_world(travel=100.0)
        w.power["jetpack"] = 3.0
        place_player(w, y=config.JET_Y)
        train_at(w, 100.0)
        collision.check_collisions(w, quiet_services(), 1 / 60.0)
        self.assertEqual(w.state, "playing")

    def test_board_absorbs_one_hit(self):
        w = new_world(travel=100.0)
        w.power["board"] = 5.0
        place_player(w)
        car = train_at(w, 100.0)
        sound = RecordingSound()
        collision.check_collisions(w, Services(sound=sound), 1 / 60.0)
        self.assertEqual(w.state, "playing")
        self.assertEqual(w.power["board"], 0.0)
        self.assertAlmostEqual(w.invuln, 1.3, places=6)
        self.assertLess(car.s, -1.0e5)
        self.assertIn("board", sound.played)

    def test_invulnerable_after_board(self):
        w = new_world(travel=100.0)
        w.invuln = 1.0
        place_player(w)
        train_at(w, 100.0)
        collision.check_collisions(w, quiet_services(), 1 / 60.0)
        self.assertEqual(w.state, "playing")

    def test_roof_walk_is_safe(self):
        w = new_world(travel=100.0)
        place_player(w, y=config.TRAIN_ROOF)
        train_at(w, 100.0, walkable=True)
        collision.check_collisions(w, quiet_services(), 1 / 60.0)
        self.assertEqual(w.state, "playing")

    def test_side_entry_into_car_kills(self):
        w = new_world(travel=100.0)
        place_player(w, y=0.0)
        train_at(w, 100.0, walkable=True)
        collision.check_collisions(w, quiet_services(), 1 / 60.0)
        self.assertEqual(w.state, "dead")

    def test_coin_pickup_and_combo(self):
        w = new_world(travel=100.0, dist=100.0)
        place_player(w)
        w.coin_list.append(Coin(config.LANES[1], 1.05, 100.0))
        sound = RecordingSound()
        collision.check_collisions(w, Services(sound=sound), 1 / 60.0)
        self.assertEqual(w.coins, 1)
        self.assertEqual(w.combo, 1)
        self.assertAlmostEqual(w.combo_t, config.COMBO_TIMEOUT, places=6)
        self.assertEqual(w.coin_list, [])
        self.assertIn("coin", sound.played)

    def test_pickup_applies_power(self):
        w = new_world(travel=100.0)
        place_player(w)
        w.pickups.append(Pickup("magnet", config.LANES[1], 100.0))
        collision.check_collisions(w, quiet_services(), 1 / 60.0)
        self.assertAlmostEqual(w.power["magnet"], config.POWER_TIME["magnet"], places=6)
        self.assertTrue(w.toast)
        # 拾取后把里程标记到极远处，由下一次世界推进回收（与金币的直接移除不同）
        self.assertEqual(len(w.pickups), 1)
        self.assertLess(w.pickups[0].s, -1.0e5)
        freeze_spawns(w)
        advance.advance(w, 1 / 60.0)
        self.assertEqual(w.pickups, [])

    def test_death_records_best_and_clears_combo(self):
        w = new_world(travel=100.0, dist=500.0, coins=5, combo=9, best=0)
        place_player(w)
        train_at(w, 100.0)
        sound = RecordingSound()
        saves = []
        collision.check_collisions(w, Services(sound=sound, persist=lambda: saves.append(1)),
                                   1 / 60.0)
        self.assertEqual(w.state, "dead")
        self.assertEqual(w.combo, 0)
        self.assertTrue(w.new_record)
        self.assertEqual(w.best, w.score)
        self.assertTrue(saves)
        self.assertIn("crash", sound.played)


class PowerupTest(unittest.TestCase):
    def test_tick_decrements_timers(self):
        w = new_world()
        w.power["magnet"] = 1.0
        w.invuln = 1.0
        w.combo = 8
        w.combo_t = 0.05
        powerups.tick(w, 0.1)
        self.assertAlmostEqual(w.power["magnet"], 0.9, places=6)
        self.assertAlmostEqual(w.invuln, 0.9, places=6)
        self.assertEqual(w.combo, 0)

    def test_tick_never_negative(self):
        w = new_world()
        w.power["x2"] = 0.01
        powerups.tick(w, 1.0)
        self.assertEqual(w.power["x2"], 0.0)

    def test_magnet_pulls_coins(self):
        w = new_world(travel=100.0)
        place_player(w, lane=1)
        w.power["magnet"] = 5.0
        coin = Coin(config.LANES[0], 1.05, 105.0)
        w.coin_list.append(coin)
        powerups.magnet(w, 0.1)
        # 横向朝玩家收敛、纵向拉到玩家身前
        self.assertGreater(coin.x, config.LANES[0])
        self.assertLess(abs(coin.x - w.player.x), abs(config.LANES[0] - w.player.x))
        self.assertLess(coin.s, 105.0)

    def test_magnet_ignores_far_coins(self):
        w = new_world(travel=100.0)
        place_player(w, lane=1)
        w.power["magnet"] = 5.0
        coin = Coin(config.LANES[0], 1.05, 100.0 + config.MAGNET_RANGE + 5.0)
        w.coin_list.append(coin)
        powerups.magnet(w, 0.1)
        self.assertAlmostEqual(coin.x, config.LANES[0], places=9)

    def test_apply_sets_timer_and_toast(self):
        w = new_world()
        powerups.apply(w, quiet_services(), "jetpack")
        self.assertAlmostEqual(w.power["jetpack"], config.POWER_TIME["jetpack"], places=6)
        self.assertTrue(w.toast)
        self.assertTrue(w.particles)


class EffectsTest(unittest.TestCase):
    def test_burst_creates_particles(self):
        w = new_world()
        effects.burst(w, 0.0, 1.0, 0.0)
        self.assertEqual(len(w.particles), 9)

    def test_particles_age_and_die(self):
        w = new_world()
        effects.burst(w, 0.0, 1.0, 0.0)
        for _ in range(120):
            effects.update_particles(w, 1 / 60.0)
        self.assertEqual(w.particles, [])

    def test_draw_particles_no_crash(self):
        w = new_world()
        effects.burst(w, 0.0, 1.0, 0.0)
        effects.draw_particles(_support.make_surface(), Camera(), w)


class SimulationTest(unittest.TestCase):
    def test_menu_cruises(self):
        w = World()
        cam = Camera()
        for _ in range(60):
            simulation.update(w, cam, quiet_services(), 1 / 60.0)
        self.assertEqual(w.state, "menu")
        self.assertGreater(w.travel, 0.0)

    def test_playing_runs_and_camera_follows(self):
        with seeded(5):
            w = World()
            advance.start_run(w)
            cam = Camera()
            for _ in range(240):
                simulation.update(w, cam, quiet_services(), 1 / 60.0)
        # 不做躲避，可能已经撞车；只要求模拟不抛异常且世界确实推进了
        self.assertIn(w.state, ("playing", "dead"))
        self.assertGreater(w.travel, 40.0)
        self.assertNotEqual(cam.fwd, (0.0, 0.0, 1.0))

    def test_dead_state_counts_time(self):
        w = new_world(state="dead", dead_t=0.0)
        cam = Camera()
        simulation.update(w, cam, quiet_services(), 0.1)
        self.assertAlmostEqual(w.dead_t, 0.1, places=6)

    def test_paused_state_is_frozen(self):
        w = new_world(state="paused", travel=100.0)
        cam = Camera()
        simulation.update(w, cam, quiet_services(), 0.1)
        self.assertEqual(w.travel, 100.0)


if __name__ == "__main__":
    unittest.main()
