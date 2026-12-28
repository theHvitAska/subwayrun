#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""比对两次行为探针的输出，验证重构前后行为是否逐帧一致。

用法：
    python tools/compare_probe.py <baseline.json> <after.json>

判定标准：
- 逐帧状态指纹（frames）必须完全一致；
- 抽样像素指纹（pixels）必须完全一致；
- 死亡次数与结束状态必须一致。

任何一项不一致都会打印第一处差异的帧号与当时的完整状态快照，便于定位。
"""

import json
import sys


def load(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def first_diff(a, b):
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return i
    if len(a) != len(b):
        return min(len(a), len(b))
    return None


def sample_at(doc, frame):
    best = None
    for s in doc.get("samples", []):
        if s["frame"] <= frame:
            best = s
    return best


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    base, after = load(sys.argv[1]), load(sys.argv[2])
    problems = []

    if base.get("frames") != after.get("frames"):
        problems.append("帧数不同: %s vs %s" % (base.get("frames"), after.get("frames")))
    if base.get("deaths") != after.get("deaths"):
        problems.append("死亡次数不同: %s vs %s" % (base.get("deaths"), after.get("deaths")))
    if base.get("final_state") != after.get("final_state"):
        problems.append("结束状态不同: %s vs %s" % (base.get("final_state"), after.get("final_state")))

    d = first_diff(base["hashes"], after["hashes"])
    if d is not None:
        problems.append("状态指纹在第 %d 帧出现差异" % d)
        sb = sample_at(base, d)
        sa = sample_at(after, d)
        if sb:
            problems.append("  基线最近快照(帧 %d): %s" % (sb["frame"], json.dumps(sb["snapshot"], ensure_ascii=False)))
        if sa:
            problems.append("  重构最近快照(帧 %d): %s" % (sa["frame"], json.dumps(sa["snapshot"], ensure_ascii=False)))

    for frame, h in base["pixels"].items():
        h2 = after["pixels"].get(frame)
        if h != h2:
            problems.append("像素指纹在第 %s 帧不同: %s vs %s" % (frame, h, h2))
            break

    if problems:
        print("❌ 行为不一致")
        for p in problems:
            print(" -", p)
        return 1

    print("✅ 行为一致：%d 帧状态指纹、%d 张像素指纹、死亡 %d 次、结束状态 %s 全部相同" % (
        len(base["hashes"]), len(base["pixels"]), base["deaths"], base["final_state"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
