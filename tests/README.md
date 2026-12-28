# 测试

离屏自动化测试，只依赖标准库 `unittest` 与 pygame，不需要真实显示/音频设备。

## 运行

```bash
python -m unittest discover -s tests        # 全部用例（约 1 秒）
python -m unittest discover -s tests -v     # 逐条列出
python -m unittest tests.test_core          # 单个模块（需在项目根目录执行）
```

## 约定

- 每个模块开头先 `import _support`：它把 `src/`（源码根）与项目根加入 `sys.path`、把 SDL 驱动设为
  `dummy`、并提供构造辅助（`new_world`、`place_player`、`freeze_spawns`、`seeded`）。
- 源码采用 src/ 布局，测试通过 `_support` 挂载 `src/`，因此不需要安装或设置 `PYTHONPATH`。
- 存档一律写临时目录（`SandboxGame` 重写 `_best_path()`），**不会污染 `~/.subway_run_3d.json`**。
- 用例之间互不依赖：`World` 都是当场构造的，不共享游戏状态。

## 模块

| 文件 | 覆盖 |
| --- | --- |
| `test_core.py` | 常量不变量、地形连续性、数学工具、`World` 状态与派生量、实体行为 |
| `test_world.py` | 关卡生成、车道保底、登车设施、世界推进与回收 |
| `test_gameplay.py` | 支撑面、碰撞与道具豁免、金币连击、道具计时与磁铁、粒子、单帧模拟 |
| `test_assets.py` | OBJ/MTL 解析与简化、非法输入、模型目录解析（含旧目录回落）、配置包、字体（含内置字体校验）、程序化音效、F2 导入 |
| `test_storage_services.py` | 存档往返与各种损坏形态、副作用出口的降级 |
| `test_render.py` | 相机、渲染器剔除/裁剪/雾/排序、场景绘制、HUD |
| `test_compat.py` | `subway_run_3d` 兼容入口、`Game` 旧字段与旧方法 |
| `test_cli.py` | 命令行参数、`--version` / `--check`、自检模块 |

## 与其他检查的关系

| 工具 | 用途 | 耗时 |
| --- | --- | --- |
| `tests/`（本目录） | 单元与集成测试，秒级 | ~1 s |
| `python subway_run_3d.py --check` | 环境与不变量自检 | ~1 s |
| `tools/verify_refactor.py` | 重构验收：兼容接口 + 容错 + 性能 | ~5 s |
| `tools/behavior_probe.py` + `tools/compare_probe.py` | 重构前后逐帧行为等价 | 分钟级 |
