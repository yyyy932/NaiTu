# 奶图 Naitu

奶图是 Windows 10/11 64 位桌面截图和录屏工具。截完图后，可从屏幕顶部自动隐藏的图片栏拖出图片，或打开内置编辑器继续处理。需要记录操作过程时，可以录制屏幕和电脑播放的声音，再剪去多余片段。

## 下载与使用

[下载奶图 v0.1.0 Windows 64 位便携版（约 96 MB）](https://github.com/yyyy932/NaiTu/releases/download/v0.1.0/NaiTu-Windows-x64-portable.zip) · [查看发布页](https://github.com/yyyy932/NaiTu/releases/latest)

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

## 录屏与剪辑

在首页选择鼠标所在显示器的全屏画面，或框选同一显示器内的区域。按 Ctrl + K 后有 3 秒倒计时。再次按下快捷键，或点击“结束录制”，即可保存 MP4。录制采用 H.264 视频、AAC 音频和 30 fps，音频来自默认扬声器。保存目录可在首页修改。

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
