# -*- coding: utf-8 -*-
"""项目配置：常量、调色板、路径与模型槽位——整个项目唯一的数值来源。

目录约定（src/ 布局）::

    <项目根>/
      src/conf/config.py   ← 本文件：数值与路径
      src/asset/models/    ← 自定义模型（文件名 = 槽位）
      src/font/            ← 可选的内置字体
      src/subwayrun/       ← 代码

- 所有模块从这里取数，文档（`docs/`）中的数值也以本文件为准。
- 本模块不 import 任何项目内模块，因此不会产生循环依赖。
- 派生量（焦距、归一化光照、天空图光带位置、最大坡度）沿用单文件版本的
  计算顺序与写法，保证数值逐位一致。
"""

import math
import os

# ---------------------------------------------------------------------------
# 路径
# ---------------------------------------------------------------------------
_PKG_DIR = os.path.dirname(os.path.abspath(__file__))    # <root>/src/conf
_SRC_DIR = os.path.dirname(_PKG_DIR)                     # <root>/src
# src/ 布局下项目根目录是 src 的上一级；扁平布局下就是包所在目录。
BASE_DIR = (os.path.dirname(_SRC_DIR)
            if os.path.basename(_SRC_DIR) == "src" else _SRC_DIR)

SRC_DIR = _SRC_DIR
ASSET_DIR = os.path.join(SRC_DIR, "asset")               # 资源根
MODELS_DIR = os.path.join(ASSET_DIR, "models")           # 自定义模型槽位目录
FONT_DIR = os.path.join(SRC_DIR, "font")                 # 可选的内置字体目录
# 兼容：旧版本把模型放在 <项目根>/models，仍会被识别（见 models.default_models_dir）
LEGACY_MODELS_DIR = os.path.join(BASE_DIR, "models")

# ---------------------------------------------------------------------------
# 基础常量
# ---------------------------------------------------------------------------
WIDTH, HEIGHT = 1280, 720
FPS = 60

NEAR = 0.25                       # 近裁剪面
FOV_Y = math.radians(62.0)        # 垂直视角
FOCAL = (HEIGHT * 0.5) / math.tan(FOV_Y * 0.5)

FOG_START, FOG_END = 28.0, 110.0  # 雾的起止距离
FOG_COLOR = (37, 50, 80)

SKY_TOP = (10, 13, 24)
SKY_BOT = (26, 32, 48)
HORIZON_GLOW = (58, 82, 132)

LIGHT = (-0.35, 0.85, -0.40)      # 主光：左上前方
_ln = math.sqrt(sum(c * c for c in LIGHT))
LIGHT = tuple(c / _ln for c in LIGHT)
LIGHT2 = (0.50, 0.20, 0.30)       # 补光：右侧，避免侧墙全黑
_ln2 = math.sqrt(sum(c * c for c in LIGHT2))
LIGHT2 = tuple(c / _ln2 for c in LIGHT2)

LANES = (-2.35, 0.0, 2.35)        # 三条跑道
TRACK_HALF = 4.55                 # 路面半宽
SPAWN_Z = 118.0                   # 障碍物生成位置（雾里）
DESPAWN_Z = -20.0

GRAVITY = 42.0
JUMP_V = 14.2
LANE_SPEED = 17.0                 # 换道插值速度
ROLL_TIME = 0.55

# 道具与连击
POWER_TIME = {"magnet": 7.0, "board": 9.0, "x2": 9.0, "jetpack": 6.0}
JET_Y = 3.15                       # 喷气背包巡航高度
COMBO_STEP = 8                     # 每 8 枚金币提升一级连击倍率
COMBO_MAX = 5                      # 连击倍率上限 x6（再乘双倍道具）
COMBO_TIMEOUT = 4.0                # 多久不吃币就断连

# 登车斜坡 / 可通行车厢 / 外侧行驶列车
RAMP_LEN = 16.0                    # 坡道沿里程的长度（通到车顶）
RAMP_H = 2.47                      # 车顶高度（2.5 的箱体贴坡后约 2.47）
RAMP_HALF = 0.82                   # 坡道半宽
TRAIN_ROOF = 2.47                  # 可通行列车的车顶高度
BOARDING_SPACING = 260.0           # 两组登车设施的间距
ONCOMING_SPEED = 17.0              # 迎面列车（主车道）的速度上限
PICKUP_CHANCE = 0.24               # 每组障碍附带道具的概率
MAGNET_RANGE = 17.0                # 磁铁吸附距离

SPEED_BASE, SPEED_MAX = 17.0, 37.0

# ---------------------------------------------------------------------------
# 地形：跑道沿里程 s 高低起伏（三组正弦叠加，坡度平缓、可无限延伸）
# ---------------------------------------------------------------------------
TRACK_WAVES = (
    (0.0260, 3.80, 0.00),   # 主起伏：波长约 240，振幅 3.8
    (0.0480, 0.80, 2.10),   # 小颠簸：让坡面不那么"规矩"
    (0.0095, 2.30, 4.40),   # 长趋势：大缓坡
)
T_W1, T_A1, T_P1 = TRACK_WAVES[0]
T_W2, T_A2, T_P2 = TRACK_WAVES[1]
T_W3, T_A3, T_P3 = TRACK_WAVES[2]

MAX_SLOPE = T_A1 * T_W1 + T_A2 * T_W2 + T_A3 * T_W3   # 最陡 ≈ 0.18（10°）
CAM_PITCH = -0.11        # 平地时的基准俯角
CAM_BACK = -8.2          # 相机在玩家身后的 z
CAM_HORIZ = 17.2         # 相机到注视点的水平距离
BG_PAD = 900             # 天空图上下额外预留的像素
BG_GLOW = BG_PAD // 2 + int(HEIGHT * 0.41)   # 光带在天空图内的 y

PLAYER_H = 1.86                   # 站立碰撞高度
ROLL_H = 0.86                     # 翻滚碰撞高度

# ---------------------------------------------------------------------------
# 调色板
# ---------------------------------------------------------------------------
C_HOODIE = (54, 132, 232)
C_JEANS = (46, 58, 92)
C_SKIN = (246, 206, 168)
C_CAP = (228, 72, 72)
C_PACK = (246, 190, 62)
C_SHOE = (232, 232, 240)

GROUND_A = (49, 55, 71)
GROUND_B = (45, 51, 67)
C_LINE = (146, 162, 198)
WALL_A = (74, 82, 108)
WALL_B = (64, 71, 95)
C_NEON = ((86, 224, 240), (240, 112, 192))
ZONES = (
    ((74, 82, 108), (64, 71, 95)),    # 隧道段：冷蓝
    ((62, 86, 84), (52, 74, 72)),     # 检修段：偏绿
    ((92, 72, 88), (78, 62, 76)),     # 商业段：偏紫
)
AD_COLORS = ((196, 88, 72), (64, 132, 196), (222, 168, 70), (92, 168, 128))
C_GOLD = (255, 198, 60)
C_GOLD2 = (255, 232, 150)
PICKUP_COLOR = {
    "magnet": (244, 78, 92),
    "board": (86, 222, 232),
    "x2": (184, 116, 248),
    "jetpack": (255, 158, 68),
}
PICKUP_NAME = {
    "magnet": ("磁铁", "MAGNET"), "board": ("滑板", "BOARD"),
    "x2": ("双倍得分", "2X SCORE"), "jetpack": ("喷气背包", "JETPACK"),
}

TRAIN_COLORS = ((198, 66, 74), (58, 132, 198), (232, 148, 52), (86, 168, 128))

# ---------------------------------------------------------------------------
# 自定义模型
# ---------------------------------------------------------------------------
MAX_MESH_TRIS = 340
MODEL_SLOTS = ("train", "barrier", "bar", "player")
