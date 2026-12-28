# -*- coding: utf-8 -*-
"""自定义 3D 模型（OBJ）。

约定：把 .obj 放进模型目录（`src/asset/models/`），文件名即"槽位"：
    train.obj     替换列车
    barrier.obj   替换矮栏
    bar.obj       替换横杆
    player.obj    替换玩家
旧版本的 `<项目根>/models/` 仍然兼容（见 `default_models_dir()`）。
模型的局部坐标会被自动归一化：水平居中、底面贴 y=0、整体塞进该槽位的包围盒，
所以任何尺寸/朝向的模型都能直接用。材质颜色读同名 .mtl 的 Kd。
面数超过上限会自动做顶点聚类简化。

对外接口：`load_obj(path, name)`、`load_models(folder)`、`Mesh`。
解析失败抛 `ModelLoadError`（`ValueError` 的子类），调用方按原来的
`except Exception` 兜底即可，行为与单文件版本一致。
"""

import math
import os

from conf.config import (LEGACY_MODELS_DIR, MAX_MESH_TRIS, MODELS_DIR,
                        MODEL_SLOTS)
from .errors import ModelLoadError
from .log import get_logger

log = get_logger(__name__)


class Mesh:
    __slots__ = ("name", "verts", "faces", "normals", "colors", "has_mtl", "tris")

    def __init__(self, name, verts, faces, colors, has_mtl):
        self.name = name
        self.verts = verts
        self.faces = faces
        self.colors = colors
        self.has_mtl = has_mtl
        self.tris = len(faces)
        self.normals = []
        for i0, i1, i2, _ in faces:
            a, b, c = verts[i0], verts[i1], verts[i2]
            ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
            vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
            nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
            ln = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
            self.normals.append((nx / ln, ny / ln, nz / ln))


def _load_mtl(path):
    """读 .mtl 里的漫反射色 Kd。"""
    colors = {}
    cur = None
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                p = line.split()
                if not p:
                    continue
                if p[0] == "newmtl" and len(p) > 1:
                    cur = p[1]
                    colors[cur] = (200, 202, 210)
                elif p[0] == "Kd" and cur and len(p) >= 4:
                    try:
                        colors[cur] = tuple(
                            max(0, min(255, int(round(float(v) * 255)))) for v in p[1:4])
                    except ValueError:
                        pass
    except OSError as exc:
        log.debug("读取材质失败 %s: %s", path, exc)
    return colors


def _cluster(verts, faces, res):
    """顶点聚类简化：把空间网格内的顶点合并，丢掉退化三角形。"""
    mn = [min(v[i] for v in verts) for i in range(3)]
    mx = [max(v[i] for v in verts) for i in range(3)]
    span = max(mx[0] - mn[0], mx[1] - mn[1], mx[2] - mn[2]) or 1.0
    cell = span / res
    index = {}
    acc = []
    sums = []
    remap = [0] * len(verts)
    for i, v in enumerate(verts):
        k = (int((v[0] - mn[0]) / cell), int((v[1] - mn[1]) / cell),
             int((v[2] - mn[2]) / cell))
        j = index.get(k)
        if j is None:
            j = len(sums)
            index[k] = j
            sums.append([0.0, 0.0, 0.0])
            acc.append(0)
        sv = sums[j]
        sv[0] += v[0]
        sv[1] += v[1]
        sv[2] += v[2]
        acc[j] += 1
        remap[i] = j
    new_verts = [(s[0] / n, s[1] / n, s[2] / n) for s, n in zip(sums, acc)]
    new_faces = []
    for i0, i1, i2, ci in faces:
        a, b, c = remap[i0], remap[i1], remap[i2]
        if a != b and b != c and a != c:
            new_faces.append((a, b, c, ci))
    return new_verts, new_faces


def load_obj(path, name=""):
    """解析 OBJ，返回归一化到单位包围盒的 Mesh（x/z 居中，底面 y=0）。"""
    verts = []
    faces = []
    colors = [(200, 202, 210)]
    color_index = {}
    mtl = {}
    cur = 0
    base = os.path.dirname(path)
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            p = line.split()
            if not p:
                continue
            tag = p[0]
            if tag == "v" and len(p) >= 4:
                try:
                    verts.append((float(p[1]), float(p[2]), float(p[3])))
                except ValueError:
                    pass
            elif tag == "f" and len(p) >= 4:
                idx = []
                for tok in p[1:]:
                    s0 = tok.split("/")[0]
                    if not s0:
                        continue
                    i = int(s0)
                    i = i - 1 if i > 0 else len(verts) + i
                    if 0 <= i < len(verts):
                        idx.append(i)
                for j in range(1, len(idx) - 1):
                    faces.append((idx[0], idx[j], idx[j + 1], cur))
            elif tag == "usemtl" and len(p) > 1:
                nm = p[1]
                if nm not in color_index:
                    color_index[nm] = len(colors)
                    colors.append(mtl.get(nm, (200, 202, 210)))
                cur = color_index[nm]
            elif tag == "mtllib" and len(p) > 1:
                mtl = _load_mtl(os.path.join(base, p[1]))
    if not verts or not faces:
        raise ModelLoadError("没有可用的顶点/三角面")

    # 统一朝向：有向体积为负说明面是顺时针绕的，翻过来
    vol = 0.0
    for i0, i1, i2, _ in faces:
        a, b, c = verts[i0], verts[i1], verts[i2]
        vol += (a[0] * (b[1] * c[2] - b[2] * c[1])
                - a[1] * (b[0] * c[2] - b[2] * c[0])
                + a[2] * (b[0] * c[1] - b[1] * c[0]))
    if vol < 0:
        faces = [(i0, i2, i1, ci) for i0, i1, i2, ci in faces]

    # 面数超限就逐级简化
    if len(faces) > MAX_MESH_TRIS:
        for res in (56, 44, 34, 26, 20, 15, 11, 8, 6, 4, 3):
            verts, faces = _cluster(verts, faces, res)
            if len(faces) <= MAX_MESH_TRIS:
                break

    # 归一化到单位盒：x/z 居中到 [-0.5,0.5]，y 从 0 到 1
    mnx = min(v[0] for v in verts); mxx = max(v[0] for v in verts)
    mny = min(v[1] for v in verts); mxy = max(v[1] for v in verts)
    mnz = min(v[2] for v in verts); mxz = max(v[2] for v in verts)
    ex = (mxx - mnx) or 1.0
    ey = (mxy - mny) or 1.0
    ez = (mxz - mnz) or 1.0
    cx = (mnx + mxx) * 0.5
    cz = (mnz + mxz) * 0.5
    unit = [((v[0] - cx) / ex, (v[1] - mny) / ey, (v[2] - cz) / ez) for v in verts]
    return Mesh(name or os.path.basename(path), unit, faces, colors, bool(mtl))


def default_models_dir():
    """模型目录：优先 `src/asset/models/`，不存在时回落到旧的 `<项目根>/models/`。"""
    if os.path.isdir(MODELS_DIR):
        return MODELS_DIR
    if os.path.isdir(LEGACY_MODELS_DIR):
        return LEGACY_MODELS_DIR
    return MODELS_DIR


def load_models(folder=None):
    """扫描模型目录下与槽位同名的 .obj。返回 ({slot: Mesh}, 提示文本)。

    `folder` 省略时使用 `default_models_dir()`。
    """
    folder = folder or default_models_dir()
    got = {}
    notes = []
    for slot in MODEL_SLOTS:
        path = os.path.join(folder, slot + ".obj")
        if not os.path.exists(path):
            continue
        try:
            m = load_obj(path, slot)
            got[slot] = m
            notes.append("%s(%d面)" % (slot, m.tris))
        except Exception as e:
            log.warning("模型槽位 %s 加载失败: %s", slot, e)
            notes.append("%s 失败:%s" % (slot, e))
    return got, notes
