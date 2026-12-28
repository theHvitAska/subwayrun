# -*- coding: utf-8 -*-
"""渲染与界面测试：相机、渲染器、场景绘制、HUD。"""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _support  # noqa: E402,F401
from _support import make_surface, new_world, place_player, seeded  # noqa: E402

import pygame  # noqa: E402

from subwayrun import config, hud, scene, worldgen  # noqa: E402
from subwayrun.camera import Camera  # noqa: E402
from subwayrun.entities import Coin, Obstacle, Pickup  # noqa: E402
from subwayrun.models import Mesh  # noqa: E402
from subwayrun.renderer import Renderer  # noqa: E402


def front_quad(z=6.0, y=3.0):
    return ((-1, y, z), (1, y, z), (1, y, z + 1), (-1, y, z + 1))


class CameraTest(unittest.TestCase):
    def test_look_at_is_orthonormal(self):
        cam = Camera()
        cam.look_at((0.0, 3.0, -8.0), (0.0, 3.0, 10.0))
        for v in (cam.right, cam.up, cam.fwd):
            self.assertAlmostEqual(math.sqrt(sum(c * c for c in v)), 1.0, places=6)
        dot = sum(a * b for a, b in zip(cam.right, cam.up))
        self.assertAlmostEqual(dot, 0.0, places=6)

    def test_to_cam_maps_forward_axis(self):
        cam = Camera()
        cam.look_at((0.0, 3.0, -8.0), (0.0, 3.0, 10.0))
        x, y, z = cam.to_cam((0.0, 3.0, 2.0))
        self.assertAlmostEqual(x, 0.0, places=6)
        self.assertAlmostEqual(y, 0.0, places=6)
        self.assertAlmostEqual(z, 10.0, places=6)

    def test_roll_rotates_basis(self):
        cam = Camera()
        cam.look_at((0.0, 3.0, -8.0), (0.0, 3.0, 10.0), roll=0.3)
        self.assertNotAlmostEqual(cam.right[1], 0.0, places=3)


class RendererTest(unittest.TestCase):
    def setUp(self):
        self.r = Renderer(make_surface())

    def test_front_face_is_kept(self):
        self.r.begin()
        self.r.quad(front_quad(), (200, 200, 200), (0.0, 0.0, -1.0))
        self.assertEqual(len(self.r.faces), 1)

    def test_back_face_is_culled(self):
        self.r.begin()
        self.r.quad(front_quad(), (200, 200, 200), (0.0, 0.0, 1.0))
        self.assertEqual(len(self.r.faces), 0)

    def test_cull_can_be_disabled(self):
        self.r.begin()
        self.r.quad(front_quad(), (200, 200, 200), (0.0, 0.0, 1.0), cull=False)
        self.assertEqual(len(self.r.faces), 1)

    def test_far_face_is_dropped(self):
        self.r.begin()
        self.r.quad(front_quad(z=config.FOG_END + 200.0), (200, 200, 200),
                    (0.0, 0.0, -1.0), cull=False)
        self.assertEqual(len(self.r.faces), 0)

    def test_behind_camera_is_dropped(self):
        self.r.begin()
        self.r.quad(((-1, 3, -20), (1, 3, -20), (1, 3, -19), (-1, 3, -19)),
                    (200, 200, 200), None, cull=False)
        self.assertEqual(len(self.r.faces), 0)

    def test_box_adds_faces(self):
        self.r.begin()
        self.r.box(0.0, 3.0, 6.0, 1.0, 1.0, 1.0, (120, 140, 160))
        self.assertGreater(len(self.r.faces), 0)
        self.assertLessEqual(len(self.r.faces), 6)

    def test_disc_and_billboard(self):
        self.r.begin()
        self.r.disc(0.0, 3.0, 6.0, 0.4, 0.4, (255, 200, 60))
        self.r.billboard(0.0, 3.0, 6.0, 0.5, 0.3, (255, 255, 255))
        self.assertEqual(len(self.r.faces), 2)

    def test_mesh(self):
        verts = [(-0.5, 0.0, -0.5), (0.5, 0.0, -0.5), (0.0, 1.0, 0.0)]
        faces = [(0, 1, 2, 0)]
        m = Mesh("t", verts, faces, [(200, 200, 200)], False)
        self.r.begin()
        self.r.mesh(m, 0.0, 2.0, 6.0, 1.0, 1.0, 1.0)
        self.assertGreaterEqual(len(self.r.faces), 0)

    def test_flush_sorts_far_to_near(self):
        self.r.begin()
        self.r.quad(front_quad(z=5.0), (200, 200, 200), (0.0, 0.0, -1.0))
        self.r.quad(front_quad(z=20.0), (100, 100, 100), (0.0, 0.0, -1.0))
        self.r.flush()
        depths = [f[0] for f in self.r.faces]
        self.assertEqual(depths, sorted(depths, reverse=True))

    def test_fog_blends_far_faces(self):
        self.r.begin()
        self.r.quad(front_quad(z=5.0), (255, 255, 255), (0.0, 0.0, -1.0), lit=False)
        near = self.r.faces[0][2]
        self.r.begin()
        self.r.quad(front_quad(z=config.FOG_END - 1.0), (255, 255, 255),
                    (0.0, 0.0, -1.0), lit=False)
        far = self.r.faces[0][2]
        self.assertNotEqual(near, far)


class SceneTest(unittest.TestCase):
    def test_background_size(self):
        bg = scene.make_background()
        self.assertEqual(bg.get_size(), (config.WIDTH, config.HEIGHT + config.BG_PAD))

    def test_draw_background(self):
        surf = make_surface()
        scene.draw_background(surf, scene.make_background(), config.CAM_PITCH)

    def test_empty_world_draws_ground_only(self):
        w = new_world()
        r = Renderer(make_surface())
        r.begin()
        scene.draw_world(r, w, {})
        self.assertGreater(len(r.faces), 0)

    def test_full_scene_draws_everything(self):
        with seeded(7):
            w = new_world()
            worldgen.spawn_pattern(w, 40.0)
            worldgen.spawn_boarding(w, 60.0)
        w.coin_list.append(Coin(0.0, 1.0, 12.0))
        w.pickups.append(Pickup("board", 0.0, 14.0))
        w.obstacles.append(Obstacle("barrier", config.LANES[1], 0.0, 20.0, 2.0, 0.86, 0.55))
        w.obstacles.append(Obstacle("bar", config.LANES[0], 1.55, 24.0, 2.0, 1.05, 0.55))
        w.power["board"] = 3.0
        w.power["magnet"] = 3.0
        w.power["jetpack"] = 3.0
        place_player(w, y=1.0)
        r = Renderer(make_surface())
        r.begin()
        scene.draw_world(r, w, {})
        self.assertGreater(len(r.faces), 100)
        r.flush()

    def test_train_lift_is_non_negative(self):
        for s in (0.0, 120.0, 480.0, 960.0):
            lift = scene.train_lift(s, 8.5, 0.12)
            self.assertGreaterEqual(lift, 0.02)


class HudTest(unittest.TestCase):
    def setUp(self):
        self.hud = hud.Hud()
        self.surf = make_surface()

    def test_assets(self):
        self.assertEqual(self.hud.overlay.get_size(), (config.WIDTH, config.HEIGHT))
        self.assertEqual(self.hud.pause_overlay.get_size(), (config.WIDTH, config.HEIGHT))
        self.assertEqual(self.hud.flash_surf.get_size(), (config.WIDTH, config.HEIGHT))

    def test_text_returns_rect(self):
        rect = self.hud.text(self.surf, "hi", self.hud.f_small, (255, 255, 255), (10, 10))
        self.assertGreater(rect.width, 0)

    def test_draw_menu_and_hud_and_gameover(self):
        w = new_world()
        w.state = "menu"
        self.hud.draw(self.surf, w, True, {}, [])
        self.hud.draw(self.surf, w, True, {"player": None}, ["player(1面)"])
        w.state = "playing"
        w.power["magnet"] = 3.0
        w.combo = 9
        w.hint = "提示"
        w.hint_t = 2.0
        w.toast = "获得 磁铁"
        w.toast_t = 1.0
        self.hud.draw(self.surf, w, False, {"player": None}, ["player(1面)"])
        w.state = "paused"
        self.hud.draw(self.surf, w, True, {}, [])
        w.state = "dead"
        w.dead_t = 1.0
        w.new_record = True
        self.hud.draw(self.surf, w, True, {}, [])

    def test_flash(self):
        self.hud.draw_flash(self.surf, 0.0)     # 不画
        self.hud.draw_flash(self.surf, 1.0)     # 画


if __name__ == "__main__":
    unittest.main()
