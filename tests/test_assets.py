# -*- coding: utf-8 -*-
"""资源层测试：OBJ/MTL 模型、字体、音效与运行时导入。"""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _support  # noqa: E402,F401

import conf  # noqa: E402
from conf import config as conf_config  # noqa: E402
from subwayrun import audio, config, fonts, importer, models  # noqa: E402
from subwayrun.errors import ModelLoadError  # noqa: E402

ROOT = _support.ROOT
PLAYER_OBJ = os.path.join(models.default_models_dir(), "player.obj")


class ModelTest(unittest.TestCase):
    def test_load_project_player_model(self):
        m = models.load_obj(PLAYER_OBJ, "player")
        self.assertGreater(m.tris, 0)
        self.assertLessEqual(m.tris, config.MAX_MESH_TRIS)
        self.assertEqual(len(m.faces), len(m.normals))
        for vx, vy, vz in m.verts:
            self.assertTrue(-0.5 - 1e-6 <= vx <= 0.5 + 1e-6)
            self.assertTrue(-1e-6 <= vy <= 1.0 + 1e-6)
            self.assertTrue(-0.5 - 1e-6 <= vz <= 0.5 + 1e-6)

    def test_quads_are_triangulated(self):
        folder = tempfile.mkdtemp(prefix="subwayrun_obj_")
        path = os.path.join(folder, "quad.obj")
        with open(path, "w", encoding="utf-8") as f:
            f.write("v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nf 1 2 3 4\n")
        m = models.load_obj(path)
        self.assertEqual(m.tris, 2)

    def test_illegal_obj_raises_value_error(self):
        folder = tempfile.mkdtemp(prefix="subwayrun_obj_")
        path = os.path.join(folder, "bad.obj")
        with open(path, "w", encoding="utf-8") as f:
            f.write("这不是 OBJ\n")
        with self.assertRaises(ModelLoadError):
            models.load_obj(path)
        # 兼容旧代码：ModelLoadError 仍然是 ValueError
        with self.assertRaises(ValueError):
            models.load_obj(path)

    def test_missing_file_raises_oserror(self):
        with self.assertRaises(OSError):
            models.load_obj(os.path.join(ROOT, "models", "__not_exist__.obj"))

    def test_over_limit_mesh_is_simplified(self):
        folder = tempfile.mkdtemp(prefix="subwayrun_obj_")
        path = os.path.join(folder, "big.obj")
        lines = []
        n = 24
        for i in range(n):
            for j in range(n):
                lines.append("v %d %d 0" % (i, j))
        for i in range(n - 1):
            for j in range(n - 1):
                a = i * n + j + 1
                b = a + 1
                c = a + n
                d = c + 1
                lines.append("f %d %d %d" % (a, b, c))
                lines.append("f %d %d %d" % (b, d, c))
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        m = models.load_obj(path)
        self.assertLessEqual(m.tris, config.MAX_MESH_TRIS)

    def test_mtl_colors(self):
        folder = tempfile.mkdtemp(prefix="subwayrun_mtl_")
        mtl = os.path.join(folder, "m.mtl")
        with open(mtl, "w", encoding="utf-8") as f:
            f.write("newmtl red\nKd 1.0 0.0 0.0\nnewmtl blue\nKd 0 0 1\n")
        colors = models._load_mtl(mtl)
        self.assertEqual(colors["red"], (255, 0, 0))
        self.assertEqual(colors["blue"], (0, 0, 255))

    def test_mtl_missing_is_tolerated(self):
        self.assertEqual(models._load_mtl(os.path.join(ROOT, "no_such.mtl")), {})

    def test_load_models_folder(self):
        got, notes = models.load_models(models.default_models_dir())
        self.assertIn("player", got)
        self.assertTrue(any("player" in n for n in notes))

    def test_load_models_defaults_to_asset_dir(self):
        got, _notes = models.load_models()
        self.assertIn("player", got)

    def test_default_models_dir_prefers_asset(self):
        self.assertEqual(models.default_models_dir(), conf_config.MODELS_DIR)

    def test_default_models_dir_falls_back_to_legacy(self):
        folder = tempfile.mkdtemp(prefix="subwayrun_models_dir_")
        legacy = os.path.join(folder, "legacy")
        os.makedirs(legacy, exist_ok=True)
        new, old = models.MODELS_DIR, models.LEGACY_MODELS_DIR
        try:
            models.MODELS_DIR = os.path.join(folder, "missing")
            models.LEGACY_MODELS_DIR = legacy
            self.assertEqual(models.default_models_dir(), legacy)
            models.MODELS_DIR = legacy          # 新目录存在时优先
            models.LEGACY_MODELS_DIR = os.path.join(folder, "missing")
            self.assertEqual(models.default_models_dir(), legacy)
        finally:
            models.MODELS_DIR, models.LEGACY_MODELS_DIR = new, old

    def test_load_models_empty_folder(self):
        folder = tempfile.mkdtemp(prefix="subwayrun_models_")
        got, notes = models.load_models(folder)
        self.assertEqual(got, {})
        self.assertEqual(notes, [])

    def test_load_models_reports_failure(self):
        folder = tempfile.mkdtemp(prefix="subwayrun_models_")
        with open(os.path.join(folder, "train.obj"), "w", encoding="utf-8") as f:
            f.write("garbage\n")
        got, notes = models.load_models(folder)
        self.assertEqual(got, {})
        self.assertTrue(any("失败" in n for n in notes))


class ConfPackageTest(unittest.TestCase):
    def test_conf_exports_constants(self):
        self.assertEqual(conf.LANES, config.LANES)
        self.assertEqual(conf_config.MAX_MESH_TRIS, config.MAX_MESH_TRIS)

    def test_subwayrun_config_is_alias(self):
        self.assertEqual(config.BASE_DIR, conf_config.BASE_DIR)
        self.assertEqual(config.MODELS_DIR, conf_config.MODELS_DIR)

    def test_paths(self):
        self.assertTrue(conf_config.MODELS_DIR.endswith(os.path.join("src", "asset", "models")))
        self.assertTrue(conf_config.FONT_DIR.endswith(os.path.join("src", "font")))
        self.assertTrue(conf_config.ASSET_DIR.startswith(conf_config.SRC_DIR))
        self.assertEqual(conf_config.LEGACY_MODELS_DIR,
                         os.path.join(conf_config.BASE_DIR, "models"))


class FontTest(unittest.TestCase):
    def test_bundled_font_dir_is_empty_by_default(self):
        self.assertIsNone(fonts._find_bundled_font())

    def test_bundled_font_ignores_unusable_files(self):
        folder = tempfile.mkdtemp(prefix="subwayrun_font_")
        with open(os.path.join(folder, "broken.ttf"), "wb") as f:
            f.write(b"not a font")
        old = fonts.FONT_DIR
        try:
            fonts.FONT_DIR = folder
            self.assertIsNone(fonts._find_bundled_font())   # 打不开就跳过，不抛异常
            self.assertIsNone(fonts._find_bundled_font())
        finally:
            fonts.FONT_DIR = old

    def test_init_sets_state(self):
        path, cn = fonts.init()
        self.assertEqual(fonts.CJK_FONT, path)
        self.assertEqual(fonts.CN, cn)

    def test_T_follows_state(self):
        fonts.CN = True
        self.assertEqual(fonts.T("中文", "EN"), "中文")
        fonts.CN = False
        self.assertEqual(fonts.T("中文", "EN"), "EN")
        fonts.init()

    def test_get_font_is_cached(self):
        a = fonts.get_font(24)
        b = fonts.get_font(24)
        self.assertIs(a, b)
        self.assertTrue(hasattr(a, "render"))


class AudioTest(unittest.TestCase):
    def test_play_and_toggle(self):
        bank = audio.SoundBank(True)
        bank.play("coin")            # 无论是否降级都不抛异常
        self.assertIs(bank.toggle(), False)
        self.assertIs(bank.toggle(), True)
        bank.play("not-exist")

    def test_disabled_is_silent(self):
        bank = audio.SoundBank(False)
        self.assertFalse(bank.enabled)
        bank.play("crash")


class ImporterTest(unittest.TestCase):
    def test_slot_mapping(self):
        self.assertEqual(importer.slot_for("/x/player.obj"), "player")
        self.assertEqual(importer.slot_for("/x/TRAIN.OBJ"), "train")
        self.assertEqual(importer.slot_for("/x/whatever.obj"), "train")

    def test_import_success(self):
        table = {}
        ok, cn, en = importer.import_model_file(PLAYER_OBJ, table)
        self.assertTrue(ok)
        self.assertIn("player", table)
        self.assertIn("面", cn)
        self.assertIn("tris", en)

    def test_import_failure_keeps_table(self):
        folder = tempfile.mkdtemp(prefix="subwayrun_import_")
        bad = os.path.join(folder, "player.obj")
        with open(bad, "w", encoding="utf-8") as f:
            f.write("garbage\n")
        table = {}
        ok, cn, en = importer.import_model_file(bad, table)
        self.assertFalse(ok)
        self.assertNotIn("player", table)
        self.assertIn("载入失败", cn)
        self.assertIn("load failed", en)

    def test_dialog_failure_is_graceful(self):
        saved = sys.modules.get("tkinter", "<absent>")
        sys.modules["tkinter"] = None
        try:
            path, err = importer.choose_obj_file()
        finally:
            if saved == "<absent>":
                sys.modules.pop("tkinter", None)
            else:
                sys.modules["tkinter"] = saved
        self.assertEqual(path, "")
        self.assertTrue(err)


if __name__ == "__main__":
    unittest.main()
