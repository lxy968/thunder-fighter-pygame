# 雷霆战机 · 黑曜星环

三分钟穿过七波敌机，迎战双轨道炮母舰「黑曜核心」。贴着弹幕飞能为主炮蓄能，抢攻炮组能切断正在锁定的射线。你也可以赌一次近距离齐射，直接打穿核心。

**Python + Pygame-CE　/　中文界面　/　单人离线　/　1.3.0 源码版**　作者 [@lxy968](https://github.com/lxy968)

![神盾战机飞过轨道日出](docs/images/menu.png)

## 先试一局

在安装了 Python 3.11 或 3.12 的 Windows 电脑上，完整解压后双击 `run_game.bat`。首次启动会在项目的 `.venv` 中安装 Pygame-CE，需要联网。后续可以离线玩。

也可在独立 Python 环境内手动启动。项目已带中文字体，游戏不需要额外安装 Blender。

```sh
python -m pip install -r requirements-game.txt
python main.py
```

- 按 **B** 直接挑战首领。演习配有三级火力和三条弹道，首领耐久较低，演习成绩单独结算。
- 按 **Enter** 配置战机。左右选机，数字 1、2、3 分别选择支援、无敌或修复，上下调整强度。再按 Enter 进入正式关卡，也可按 B 带着新配置去演习。
- 第一次推荐选「堡垒」配「战地修复」。先向右移动瞄准右舷炮组，看到锁定线后移到空隙，按住 Shift 收束火力。耐久下降时按 Q 修复。

| 彗星与友军支援 | 堡垒与战地修复 |
| --- | --- |
| ![彗星](docs/images/selection.png) | ![堡垒](docs/images/loadout.png) |

## 飞行手册

| 操作 | 效果 |
| --- | --- |
| WASD、方向键、左键拖拽战机 | 移动，主炮自动射击 |
| 按住 Shift | 减速并收束火力，敌弹和射线的判定半径由 14 缩到 7，撞机仍按机体计算 |
| 空格、右键或点击主技能 | 神盾清弹，彗星发射激光，堡垒开启火力过载 |
| Q、中键或点击战术图标 | 发动选定的战术技能 |
| 数字 1、2、3 或点击改装卡 | 在改装界面装配模块 |
| Esc | 暂停或继续，切出窗口后需手动继续 |
| 战报界面的 Enter / Esc | 以当前配置重试 / 返回机库 |

**擦弹与雷暴**　敌弹擦过外圈并安全离开，得 50 分。每颗弹只计一次，直接受击和无敌期间不计。蓄满五格触发四秒雷暴，额外增加两条弹道，射速提高 50%。雷暴期间仍能得分，结束后重新蓄能。

**战场改装**　正式关卡累计击落 10、40、85 架时暂停战斗。双轨翼炮增加一条弹道并提高基础火力，猎星飞弹成对自动追踪，回流装甲立即修复 30 点耐久并在擦弹时回血。三次机会都可以选同一项，效果只在当局保留。

| 击落 10 架后的首次改装 | 第七波与自动追踪弹 |
| --- | --- |
| ![三种改装选项](docs/images/upgrade.png) | ![战斗](docs/images/gameplay.png) |

![双轨道炮锁定后的预警](docs/images/boss.png)

**首领战**　正式关卡第 180 秒发出预警。母舰先展开交错扇阵，随后切换旋转星环，最后从两侧发射交叉弹幕。两舷炮组锁定后不再追踪，1.18 秒后发射。摧毁单侧炮组得 750 分，同时取消这一侧的射线。击破核心即可过关。

| 单侧轨道炮发射 | 第二阶段涡旋星环 |
| --- | --- |
| ![右炮已被击毁](docs/images/beam.png) | ![紫色旋转弹幕](docs/images/spiral.png) |
| ![第三阶段交叉弹幕](docs/images/crossfire.png) | ![正式关卡结算](docs/images/report.png) |

飞行战报记录时间、击落数、最高连击和擦弹数。受伤或 2.4 秒未击落敌机会中断连击。正式关卡最高分保存到 Windows 的 `%APPDATA%\NeonSortiePython\save.json` 或其他系统的 `~/NeonSortiePython/save.json`。

## 代码与验证

- `neon_sortie/app.py` 管理场景、输入与战斗。相对轨迹检测能在拖拽时捕捉掠过机心的敌弹。镜头和粒子各用独立的随机序列。
- `neon_sortie/entities.py` 负责移动、弹幕、追踪弹与首领。锁定线、伤害判定与发射光束共用同一对端点。
- `neon_sortie/arcade.py` 绘制机库、战场仪表、改装与母舰。`balance.py` 保存战机属性和七个波次的节奏。
- `tools/render_airframes.py` 使用 Blender 的物理渲染器，把现成的 3D 模型渲染成机库展示和战斗视图。游戏加载随包提供的透明 PNG。模型包内附渲染命令和原始资源出处。

```sh
python -m pip install -r requirements.txt
python -m pytest -q
python main.py --smoke-test
python main.py --visual-qa
python -m tools.campaign_replay
python -m tools.sortie_demo
```

两条回放均从主菜单模拟键盘输入，关闭存档写入，截图保存于 `qa-output/`。安装 FFmpeg 后可用 `python -m tools.sortie_demo --video` 导出带游戏音效的首领演习视频。无显示器环境可设置 SDL_VIDEODRIVER 和 SDL_AUDIODRIVER 为 dummy。更多细节见[验收记录](docs/QA.md)。

在 Windows 的项目目录运行 PowerShell 脚本 `.\build_windows.ps1` 可执行测试并构建 PyInstaller 发行包。当前源码包不包含预编译程序。

## 资源说明

本项目用于课程设计、学习和个人作品展示。战机采用 Mint 已发布的九款 CC0 模型，环境光来自 Poly Haven。主菜单与关卡背景使用 NASA 国际空间站摄影。图标来自 Lucide，中文字体由 Noto Sans SC 子集化得到，英文字标使用 Barlow Condensed。各素材的作者、用途、原始链接和授权范围见[美术来源与许可](assets/CREDITS.md)。

界面评估参考了《皇牌空战 7》的机体展示、《Sky Force Reloaded》的机型选择和《CYGNI》的弹幕辨识。游戏沿用本项目原有战斗系统、事件循环和音效。
