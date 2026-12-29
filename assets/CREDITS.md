# 黑曜星环的美术来源

游戏使用预渲染 PNG、摄影背景和本地字体。运行时离线读取，不需要 Blender，也不需要任何资源平台账号。

## 飞行器与灯光

Mint 的九个模型在各自的发布页标注 [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)。下表的原文件名对应附带的可编辑模型包。机型中文名、用途、镜头、照明、材质参数和组合方式由本项目确定。

| 用途 | 本地模型 | 作品及发布页 |
| --- | --- | --- |
| 神盾、僚机与封面 | m5.glb | [Vertical Takeoff Jump Jet](https://mint.gg/free-3d-models/vertical-takeoff-jump-jet) |
| 彗星 | stealth.glb | [Stealth Fighter Jet](https://mint.gg/free-3d-models/stealth-fighter-jet) |
| 堡垒 | m1.glb | [Sci-Fi Fighter Spaceship](https://mint.gg/free-3d-models/sci-fi-fighter-spaceship) |
| 侦察机 | mint.glb | [Sci-Fi Fighter Spacecraft](https://mint.gg/free-3d-models/sci-fi-fighter-spacecraft) |
| 机动敌机与首领发动机 | m7.glb | [Sci-Fi Spaceship](https://mint.gg/free-3d-models/sci-fi-spaceship) |
| 追击敌机 | m8.glb | [Alien Spaceship](https://mint.gg/free-3d-models/alien-spaceship) |
| 精英机与首领机翼 | m2.glb | [Stealth Bomber Flying Wing](https://mint.gg/free-3d-models/stealth-bomber-flying-wing) |
| 舰体与炮座 | m3.glb | [Space Battleship](https://mint.gg/free-3d-models/space-battleship) |
| 轨道炮 | m9.glb | [Sci-Fi Hover Drone](https://mint.gg/free-3d-models/sci-fi-hover-drone) |

模型照明使用 Greg Zaal 为 Poly Haven 创作的 [Cloud Layers](https://polyhaven.com/a/cloud_layers)，采用 [CC0 许可](https://polyhaven.com/license)。模型包内的 cloud.hdr 为 2K 版本。Blender 4.3 的渲染脚本为 `tools/render_airframes.py`。已渲染图片位于 `assets/flight/`。

## 轨道摄影

背景来自 NASA Johnson Space Center 国际空间站摄影资料。图像按镜头裁切并在游戏中叠加渐变、降亮度。感谢 NASA 及拍摄者。NASA 未赞助或认可本项目。照片适用 [NASA 图像和媒体使用指南](https://www.nasa.gov/nasa-brand-center/images-and-media/)，不包含在 CC0 模型许可中。此版本用于学习和个人作品展示。若更改用途，特别是商业宣传，请复核对应图片条款。

| 文件 | 出处 |
| --- | --- |
| earth5.jpg | NASA，[ISS067-E-362267](https://images.nasa.gov/details/iss067e362267)，太平洋上空的轨道日出 |
| earth4.jpg | NASA，[ISS055-E-023500](https://images.nasa.gov/details/iss055e023500)，加拉帕戈斯群岛 |
| earth7.jpg | NASA，[ISS074-E-0008922](https://images.nasa.gov/details/iss074e0008922)，阿留申群岛的山峰与波状云 |
| earth6.jpg | NASA / David Saint-Jacques，[ISS059-E-036736](https://images.nasa.gov/details/iss059e036736)，北太平洋上空的云层 |

## 字体、图标与声音

- [Noto Sans SC](https://github.com/google/fonts/tree/main/ofl/notosanssc) 和 [Barlow Condensed](https://github.com/google/fonts/tree/main/ofl/barlowcondensed) 采用 SIL OFL 1.1。中文字体为按本项目用字提取的 510 和 900 字重子集。英文与大号数字使用 Barlow Condensed Bold Italic。两份许可随字体保存在 fonts 目录中。增加中文文案后需更新字形子集。
- [Lucide Static 0.468.0](https://www.npmjs.com/package/lucide-static/v/0.468.0) 图标使用其原始 SVG，随 UI 设置颜色与尺寸。ISC 与 Feather MIT 许可保存在 icons/LICENSE。
- 沿用项目原有十种 WAV 音效及其生成工具。演示中按游戏触发时间混合原音效。
