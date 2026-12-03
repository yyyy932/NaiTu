# 奶图 Naitu

奶图是 Windows 10/11 64 位桌面截图和录屏工具，支持框选截图、滚动长截图、本机 OCR 和图片编辑。你可以从自动隐藏的截图栏拖出截图或录屏，也可以录制屏幕和电脑播放的声音，再用内置编辑器剪掉多余片段。

## 下载与使用

[下载最新 Windows 64 位便携版](https://github.com/yyyy932/NaiTu/releases/latest/download/NaiTu-Windows-x64-portable.zip) · [查看发布说明](https://github.com/yyyy932/NaiTu/releases/latest)

1. 下载 `NaiTu-Windows-x64-portable.zip`，将整个压缩包解压到任意文件夹。
2. 在解压后的文件夹中双击 `奶图.exe`。请将 `_internal` 文件夹和程序放在同一目录。
3. 按 `Ctrl + Alt + X` 框选截图，或按 `Ctrl + K` 开始或结束录屏。

适用于 Windows 10/11 64 位，无需安装 Python。

## 截图与文字识别

| 操作 | 默认快捷键 |
| --- | --- |
| 框选截图 | Ctrl + Alt + X |
| 全屏截图 | Ctrl + Alt + F |
| 打开截图历史 | Ctrl + Alt + H |
| 开始长截图，再按一次保存 | Ctrl + Alt + W |
| 开始或结束录屏 | Ctrl + K |

从截图打开 OCR 可以提取文字。识别在本机完成，可识别的语言取决于 Windows 已安装的 OCR 语言组件。

## 截图栏

鼠标移到屏幕左上角附近，沿当前停靠的一侧边缘停留片刻，截图栏就会展开。点击「移到左侧」或「移到顶部」可切换位置，奶图会记住选择。鼠标离开后，整条栏会自动收起。

截图时，奶图会暂时隐藏自己的截图栏。搭配已更新的独立「奶娃灵动岛」使用时，框选截图期间灵动岛会保持显示。

## 录屏与剪辑

在首页选择鼠标所在显示器的全屏画面，或框选同一显示器内的区域。按 Ctrl + K 后有 3 秒倒计时。再次按下快捷键，或点击“结束录制”，即可保存 MP4。录制采用 H.264 视频、AAC 音频和 30 fps，音频来自默认扬声器。保存目录可在首页修改。

v0.1.1 修复了音频时间戳抖动导致的短暂静音和采样丢失，适用于新录制的视频。

在视频编辑器中选取起止位置，可删除选段、设置 2 倍或 4 倍速、静音、打码，也可裁剪全片画面。多项编辑可以连续添加，支持撤销上一步、预览成片和导出新视频。

## 从源码运行

在 Windows 上安装 64 位 Python 3.12，下载并解压源码，在含有 pyproject.toml 的目录打开 PowerShell，执行以下命令。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m snapfloat
```

## 测试与打包

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m PyInstaller SnapFloat_pin.spec
```

生成的程序位于 `dist/奶图/奶图.exe`。分享程序时请保留整个 `dist/奶图` 目录及其中的依赖和许可文件。

## 许可证

奶图项目代码采用 [MIT 许可证](LICENSE)。PySide6、FFmpeg 等第三方组件沿用各自的许可证。录屏相关组件的来源和许可文件见 [licenses](src/snapfloat/assets/licenses)。
