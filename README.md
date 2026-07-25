# 雷霆战机 Python 版

这是 Unity 飞机射击项目的独立 Python/Pygame 版本。Python 版使用自己的程序入口、依赖环境和存档目录，不会修改 Unity 项目。

## 已复刻内容

- 全中文主菜单、战机选择、暂停和结算界面
- 神盾、彗星、堡垒三架战机及其独立性能
- 拦截矩阵、聚能激光、火力过载三个主技能
- 友军支援、紧急无敌、战地修复三个可选子技能
- 轻量、标准、强化三个子技能强度档位
- 鼠标抓住战机后的一对一拖拽，以及 WASD、方向键移动
- 自动射击、敌机编队、精英敌机、升级掉落和低血量反馈
- 97 秒大波红色呼吸预警、100 秒平滑压力波次
- 180 秒黑曜核心 Boss 与三阶段弹幕
- 圆形技能图标、内部读秒、底部向上冷却填充和就绪高亮
- 程序生成音效、高分存档和可调整窗口

## 操作

| 功能 | 操作 |
| --- | --- |
| 移动 | `WASD`、方向键，或鼠标左键抓住战机拖拽 |
| 主技能 | `空格`、鼠标右键，或左键点击主技能图标 |
| 战术子技能 | `q`、`Q`、鼠标中键，或左键点击技能图标 |
| 暂停/继续 | `Esc` |

鼠标点击战机外部不会瞬移。拖拽时鼠标与战机会保持初始抓取偏移。

## 从源码运行

双击 `run_game.bat`。首次使用前可在 PowerShell 中执行：

```powershell
.\build_windows.ps1
```

该脚本会准备本地虚拟环境、生成音效、运行测试并构建 Windows 独立版本。

## 发送给其他人

构建完成后，将 `雷霆战机_Windows.zip` 发送给对方。解压后运行 `雷霆战机.exe` 或双击 `启动游戏.bat`，无需安装 Python 或 Pygame。

不要只发送单独的 EXE；PyInstaller 的 `--onedir` 构建还需要同目录中的 `_internal` 运行库和资源。

## 自动验证

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
.\.venv\Scripts\python.exe main.py --smoke-test
.\.venv\Scripts\python.exe main.py --visual-qa
```

Python 版存档位于 `%APPDATA%\NeonSortiePython\save.json`。
