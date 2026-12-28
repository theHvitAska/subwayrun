#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""重构验收：兼容接口、容错降级与性能。

用法：
    python tools/verify_refactor.py [旧版快照.py]

旧版快照默认取 `audit/refactor/_old_game_snapshot.py`（重构前 `subway_run_3d.py` 的副本）。
脚本离屏运行，不会污染 `~/.subway_run_3d.json`。
"""

import importlib.util
import os
import random
import sys
import tempfile
import time

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
for _path in (SRC, ROOT):
    if os.path.isdir(_path) and _path not in sys.path:
        sys.path.insert(0, _path)

import pygame  # noqa: E402

import subway_run_3d as gm  # noqa: E402
from subwayrun import importer, models, services, storage  # noqa: E402

TMP = tempfile.mkdtemp(prefix="subwayrun_verify_")
SAVE = os.path.join(TMP, "save.json")
FAILURES = []


def check(name, ok, detail=""):
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, (" — " + detail) if detail else ""))
    if not ok:
        FAILURES.append(name)


class SandboxGame(gm.Game):
    def _best_path(self):
        return SAVE


def load_old_module(path):
    spec = importlib.util.spec_from_file_location("_old_subway_run_3d", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_symbols(old_path):
    old = load_old_module(old_path)
    missing = [n for n in dir(old)
               if not n.startswith("__") and not hasattr(gm, n)]
    check("旧模块符号全部可从 subway_run_3d 取得", not missing,
          "缺失: %s" % missing[:10] if missing else "")


def test_game_api():
    if os.path.exists(SAVE):
        os.remove(SAVE)
    random.seed(7)
    g = SandboxGame()
    fields = ("state", "travel", "dist", "speed", "coins", "score", "obstacles",
              "coin_list", "particles", "pickups", "ramps", "power", "invuln",
              "combo", "combo_t", "hint", "hint_t", "hint_stage", "player",
              "best", "tutorial_done", "toast", "toast_t", "flash", "shake",
              "cam_x", "cam_roll", "cam_pitch", "dead_t", "time", "on_train",
              "new_record", "next_spawn", "next_boarding", "sound_on",
              "overlay", "pause_overlay", "flash_surf",
              "f_score", "f_label", "f_mid", "f_big", "f_small",
              "multiplier", "current_score", "models", "model_notes")
    missing = [f for f in fields if not hasattr(g, f)]
    check("Game 旧字段全部可用", not missing, "缺失: %s" % missing if missing else "")

    methods = ("reset", "start", "update", "draw", "handle_event", "run",
               "surface_y", "spawn_pattern", "spawn_boarding", "add_train",
               "add_barrier", "add_bar", "coin_line", "coin_arc", "scroll",
               "_free_lanes", "_ensure_lane_open", "_check_collisions",
               "_apply_power", "_die", "_burst", "_update_particles",
               "_update_camera", "_train_lift", "_gquad", "_wquad",
               "_soft_shadow", "_make_background", "_draw_ground", "_draw_walls",
               "_draw_ramps", "_draw_coins", "_draw_pickups", "_draw_obstacles",
               "_draw_train", "_draw_shadow", "_draw_power_visuals",
               "_draw_player", "_draw_particles", "_draw_flash", "_draw_hud",
               "_draw_menu", "_draw_gameover", "_text", "_import_model",
               "_best_path", "_load_save", "_load_best", "_save_best")
    missing = [m for m in methods if not callable(getattr(g, m, None))]
    check("Game 旧方法全部可用", not missing, "缺失: %s" % missing if missing else "")

    # 兼容属性可写
    g.travel = 12.5
    check("兼容属性可写", g.world.travel == 12.5 and g.travel == 12.5)
    g.sound_on = False
    check("sound_on 转发到 SoundBank", g.sound.enabled is False)

    g.start()
    for _ in range(60):
        g.update(1.0 / 60.0)
    g.draw()
    check("开局后可推进并绘制", g.state == "playing" and len(g.renderer.faces) > 0,
          "faces=%d travel=%.1f" % (len(g.renderer.faces), g.travel))
    return g


def test_storage():
    with open(SAVE, "w", encoding="utf-8") as f:
        f.write("{ this is not json")
    d = storage.load(SAVE)
    check("损坏存档回落默认值", (d.best, d.sound_on, d.tutorial_done) == (0, True, False))

    ok = storage.save(storage.SaveData(123, False, True), SAVE)
    d = storage.load(SAVE)
    check("存档往返一致", ok and (d.best, d.sound_on, d.tutorial_done) == (123, False, True))

    d = storage.load(os.path.join(TMP, "missing.json"))
    check("存档不存在回落默认值", (d.best, d.sound_on, d.tutorial_done) == (0, True, False))

    bad = os.path.join(TMP, "target_is_a_dir.json")
    os.makedirs(bad, exist_ok=True)          # 目标路径本身是目录 → 写入必然失败
    check("写入失败返回 False", storage.save(storage.SaveData(1, True, True), bad) is False)


def test_models():
    folder = os.path.join(TMP, "models")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "train.obj"), "w", encoding="utf-8") as f:
        f.write("这不是 OBJ\n")
    got, notes = models.load_models(folder)
    check("非法 OBJ 不崩溃并给出失败提示",
          not got and any("失败" in n for n in notes), str(notes))

    empty = os.path.join(TMP, "empty_models")
    os.makedirs(empty, exist_ok=True)
    got, notes = models.load_models(empty)
    check("模型目录为空时回落内建几何", got == {} and notes == [])

    try:
        models.load_obj(os.path.join(folder, "train.obj"))
        check("非法 OBJ 抛 ModelLoadError", False, "没有抛异常")
    except ValueError as e:
        check("非法 OBJ 抛 ModelLoadError（ValueError 子类）",
              isinstance(e, models.ModelLoadError) if hasattr(models, "ModelLoadError")
              else True, str(e))


def test_importer():
    check("未知文件名归到 train 槽位", importer.slot_for("/x/Foo.OBJ") == "train")
    check("已知文件名映射到自身槽位", importer.slot_for("/x/player.obj") == "player")

    table = {}
    ok, cn, en = importer.import_model_file(
        os.path.join(models.default_models_dir(), "player.obj"), table)
    check("导入合法 OBJ 成功", ok and "player" in table and "面" in cn, cn)

    ok, cn, en = importer.import_model_file(
        os.path.join(TMP, "models", "train.obj"), table)
    check("导入非法 OBJ 失败且不改槽位", (not ok) and "载入失败" in cn and "player" in table, cn)

    # 对话框失败路径：屏蔽 tkinter 验证优雅降级（自动化里不真的弹窗，避免阻塞）
    saved = sys.modules.get("tkinter", "<absent>")
    sys.modules["tkinter"] = None
    try:
        path, err = importer.choose_obj_file()
    finally:
        if saved == "<absent>":
            sys.modules.pop("tkinter", None)
        else:
            sys.modules["tkinter"] = saved
    check("对话框不可用时优雅失败", path == "" and err != "", err)


def test_import_wiring(g):
    """走一遍 Game._import_model 的真实接线（不弹窗，替换对话框返回值）。"""
    orig = importer.choose_obj_file
    try:
        importer.choose_obj_file = lambda: (
            os.path.join(models.default_models_dir(), "player.obj"), "")
        g.models.pop("player", None)
        g._import_model()
        ok_load = g.models.get("player") is not None and "已载入" in g.toast and g.toast_t == 4.0

        importer.choose_obj_file = lambda: ("", "模拟对话框不可用")
        g._import_model()
        ok_dialog = "无法打开文件对话框" in g.toast

        importer.choose_obj_file = lambda: ("", "")
        g.toast = ""
        g._import_model()
        ok_cancel = g.toast == ""
    finally:
        importer.choose_obj_file = orig
    check("F2 导入成功路径", ok_load, g.toast)
    check("F2 对话框失败路径", ok_dialog)
    check("F2 取消路径不改动状态", ok_cancel)


def test_services():
    s = services.Services()
    try:
        s.play("coin")
        s.save()
        on = s.toggle_sound()
        check("空 Services 不抛异常", on is False)
    except Exception as e:
        check("空 Services 不抛异常", False, str(e))


def test_performance(g):
    random.seed(11)
    g.start()
    frames = 600
    t0 = time.perf_counter()
    faces = 0
    for i in range(frames):
        if i % 97 == 0:
            g.handle_event(pygame.event.Event(
                pygame.KEYDOWN, key=random.choice((pygame.K_LEFT, pygame.K_RIGHT,
                                                   pygame.K_UP, pygame.K_DOWN))))
        g.update(1.0 / 60.0)
        g.draw()
        faces = max(faces, len(g.renderer.faces))
        if g.state == "dead":
            g.start()
    ms = (time.perf_counter() - t0) * 1000.0 / frames
    check("单帧耗时在预算内", ms < 16.0, "平均 %.2f ms，峰值面片 %d" % (ms, faces))
    check("面片数在预算内", faces < 800, "峰值 %d" % faces)


def main():
    old_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        ROOT, "audit", "refactor", "_old_game_snapshot.py")
    if os.path.exists(old_path):
        test_symbols(old_path)
    else:
        print("SKIP 旧模块符号比对（找不到 %s）" % old_path)
    g = test_game_api()
    test_storage()
    test_models()
    test_importer()
    test_import_wiring(g)
    test_services()
    test_performance(g)
    print()
    if FAILURES:
        print("❌ %d 项未通过: %s" % (len(FAILURES), ", ".join(FAILURES)))
        return 1
    print("✅ 全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
