# 雷霆战机（Thunder Fighter）

一款使用 Python 3.11 与 Pygame-CE 独立开发的纵版飞行射击游戏。项目包含完整中文界面、三架差异化战机、可选战术子技能、动态难度、精英敌机、三阶段 Boss、自动测试以及 Windows 独立发行包。

[下载最新 Windows 独立版](https://github.com/lxy968/thunder-fighter-pygame/releases/latest)

![战斗界面](docs/images/gameplay.png)

## 项目亮点

- 完整的主菜单、战机选择、战斗、暂停与胜负结算流程
- 神盾、彗星、堡垒三架属性和主技能不同的战机
- 友军支援、紧急无敌、战地修复三种可选战术子技能
- 基于时间平滑增长的动态难度与七段敌机波次
- 97 秒红色大波预警、180 秒三阶段“黑曜核心”Boss 战
- 圆形技能图标、内部读秒、冷却填充与就绪高亮
- 支持键盘、鼠标拖拽、技能图标点击和 Windows 按键兼容检测
- 图片、字体和音效缓存，高分本地存档
- pytest 自动测试与 PyInstaller Windows 打包流程

## 游戏截图

| 技能就绪 | 激光与大波预警 |
| --- | --- |
| ![技能就绪](docs/images/skills-ready.png) | ![激光与大波预警](docs/images/laser-warning.png) |

## 操作方式

| 功能 | 操作 |
| --- | --- |
| 移动 | `WASD`、方向键，或鼠标左键抓住战机拖拽 |
| 主技能 | `空格`、鼠标右键，或左键点击主技能图标 |
| 战术子技能 | `q`、`Q`、鼠标中键，或左键点击子技能图标 |
| 暂停/继续 | `Esc` |

鼠标点击战机外部不会瞬移；拖拽过程中会保持初始抓取偏移。战机与右下角技能图标重叠时，点击会优先抓取战机。

## 技术架构

| 模块 | 职责 |
| --- | --- |
| `main.py` | 程序入口、命令行参数、冒烟测试与视觉验收 |
| `neon_sortie/app.py` | 游戏主循环、状态管理、输入、界面、战斗和技能系统 |
| `neon_sortie/entities.py` | 子弹、敌机、Boss、僚机、掉落物和粒子对象 |
| `neon_sortie/balance.py` | 战机、技能、敌人、波次与动态难度参数 |
| `neon_sortie/assets.py` | 图片、字体、音效加载与缓存 |
| `tests/` | 数值平衡、输入、技能、拖拽和运行流程测试 |

游戏使用基于 `delta time` 的移动更新和圆形碰撞检测。难度参数随战斗时间平滑变化，Boss 会根据剩余生命值切换攻击阶段；聚能激光对 Boss 设有伤害上限，避免瞬间击杀。

## 从源码运行

环境要求：

- Windows 10/11 64 位
- Python 3.11

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

已经完成环境准备时，也可以直接双击 `run_game.bat`。

## 自动测试

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
.\.venv\Scripts\python.exe main.py --smoke-test
```

当前版本包含 14 项自动测试，覆盖战机技能差异、难度曲线、波次、激光限伤、q/Q 输入、回血、无敌、技能图标点击、图标区域拖拽和 Boss 流程。

## 构建 Windows 版本

```powershell
.\build_windows.ps1
```

构建脚本会自动完成依赖安装、音效生成、测试、冒烟验证、PyInstaller 打包和 ZIP 压缩。最终生成：

```text
dist/雷霆战机/雷霆战机.exe
雷霆战机_Windows.zip
```

发布时请发送完整 ZIP，不要只复制 EXE；PyInstaller 的 `--onedir` 构建还需要同目录中的 `_internal` 运行库和资源。

## 项目结构

```text
.
├─ assets/                 # 战机图片与程序生成音效
├─ neon_sortie/            # 游戏核心代码
├─ tests/                  # pytest 自动测试
├─ tools/                  # 音效生成工具
├─ main.py                 # 程序入口
├─ requirements.txt        # Python 依赖
├─ run_game.bat            # 源码版快捷启动
└─ build_windows.ps1       # Windows 自动构建脚本
```

最高分存档位于 `%APPDATA%\NeonSortiePython\save.json`。

## 许可与资源说明

本项目目前用于课程设计、学习和个人作品展示。项目音效由 `tools/generate_audio.py` 程序生成；美术资源在二次分发或商用前需要单独确认授权范围。
