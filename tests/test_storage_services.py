# -*- coding: utf-8 -*-
"""存档与副作用出口测试。"""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _support  # noqa: E402,F401
from _support import RecordingSound  # noqa: E402

from subwayrun import services, storage  # noqa: E402


class StorageTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="subwayrun_storage_")
        self.path = os.path.join(self.folder, "save.json")

    def test_default_path_location(self):
        path = storage.default_path()
        self.assertTrue(path.endswith(storage.SAVE_NAME))
        self.assertEqual(os.path.dirname(path), os.path.expanduser("~"))

    def test_roundtrip(self):
        data = storage.SaveData(1234, False, True)
        self.assertTrue(storage.save(data, self.path))
        back = storage.load(self.path)
        self.assertEqual((back.best, back.sound_on, back.tutorial_done), (1234, False, True))

    def test_as_dict_keys(self):
        self.assertEqual(storage.SaveData(1, True, False).as_dict(),
                         {"best": 1, "sound": True, "tutorial": False})

    def test_missing_file_falls_back(self):
        d = storage.load(os.path.join(self.folder, "nope.json"))
        self.assertEqual((d.best, d.sound_on, d.tutorial_done), (0, True, False))

    def test_corrupt_json_falls_back(self):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("{ 坏掉")
        d = storage.load(self.path)
        self.assertEqual((d.best, d.sound_on, d.tutorial_done), (0, True, False))

    def test_wrong_types_fall_back(self):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write('{"best": "abc", "sound": 1, "tutorial": 0}')
        d = storage.load(self.path)
        self.assertEqual((d.best, d.sound_on, d.tutorial_done), (0, True, False))

    def test_json_list_falls_back(self):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("[1, 2, 3]")
        d = storage.load(self.path)
        self.assertEqual((d.best, d.sound_on, d.tutorial_done), (0, True, False))

    def test_unwritable_returns_false(self):
        target = os.path.join(self.folder, "dir.json")
        os.makedirs(target, exist_ok=True)
        self.assertFalse(storage.save(storage.SaveData(1, True, True), target))


class ServicesTest(unittest.TestCase):
    def test_no_dependencies(self):
        s = services.Services()
        s.play("coin")
        s.save()
        self.assertIs(s.toggle_sound(), False)

    def test_play_goes_to_sound(self):
        sound = RecordingSound()
        s = services.Services(sound=sound)
        s.play("jump")
        self.assertEqual(sound.played, ["jump"])

    def test_toggle_sound_persists(self):
        sound = RecordingSound()
        calls = []
        s = services.Services(sound=sound, persist=lambda: calls.append(1))
        self.assertIs(s.toggle_sound(), False)
        self.assertFalse(sound.enabled)
        self.assertEqual(len(calls), 1)
        self.assertIs(s.toggle_sound(), True)

    def test_persist_errors_are_swallowed(self):
        def boom():
            raise RuntimeError("磁盘炸了")

        s = services.Services(persist=boom)
        s.save()          # 不允许把异常抛回主流程

    def test_save_without_persist(self):
        services.Services().save()


if __name__ == "__main__":
    unittest.main()
