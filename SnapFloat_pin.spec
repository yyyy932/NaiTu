# PyInstaller build definition for the SnapFloat Windows desktop app.
import os
import shutil
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules
import imageio_ffmpeg

PROJECT_ROOT = Path(SPECPATH).resolve()
hidden = collect_submodules("mss")
ocr_root = Path(os.environ.get("NAITU_OCR_ENGINE", r"D:\灵动岛\奶娃灵动岛-2.9.2\engine"))


a = Analysis(
    [str(PROJECT_ROOT / "src" / "snapfloat" / "__main__.py")],
    pathex=[str(PROJECT_ROOT / "src")],
    binaries=[(imageio_ffmpeg.get_ffmpeg_exe(), "snapfloat/bin")],
    datas=[(str(PROJECT_ROOT / "src" / "snapfloat" / "assets" / "naitu.ico"), "snapfloat/assets"),
           (str(PROJECT_ROOT / "src" / "snapfloat" / "assets" / "naiwa*.png"), "snapfloat/assets"),
           (str(PROJECT_ROOT / "src" / "snapfloat" / "services" / "windows_ocr.ps1"), "snapfloat/services"),
           (str(PROJECT_ROOT / "src" / "snapfloat" / "services" / "ocr_bridge.py"), "snapfloat/services"),
           (str(PROJECT_ROOT / "src" / "snapfloat" / "assets" / "licenses"), "snapfloat/licenses")],
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[str(PROJECT_ROOT / "runtime_hook_qt_dlls.py")],
    excludes=["PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtPdf", "imageio_ffmpeg"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    name="奶图",
    icon=str(PROJECT_ROOT / "src" / "snapfloat" / "assets" / "naitu.ico"),
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="奶图",
)


# Keep the embedded interpreter separate so PyInstaller cannot merge the two
# runtimes or pull the island's unrelated translation models into this build.
if (ocr_root / "photo_ocr.py").is_file():
    target = Path(DISTPATH) / "奶图" / "_internal" / "snapfloat" / "ocr_engine"
    target.mkdir(parents=True, exist_ok=True)
    for name in ("python.exe", "python312._pth", "python312.zip", "LICENSE.txt", "photo_ocr.py"):
        shutil.copy2(ocr_root / name, target / name)
    for pattern in ("*.dll", "*.pyd"):
        for file in ocr_root.glob(pattern):
            shutil.copy2(file, target / file.name)
    for name in ("ocr_lib", "numpy", "numpy.libs", "numpy-1.26.4.dist-info", "yaml",
                 "_yaml", "PyYAML-6.0.2.dist-info", "pkg_resources", "setuptools",
                 "setuptools-78.1.1.dist-info", "_distutils_hack"):
        shutil.copytree(ocr_root / name, target / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for name in ("OCR-MODEL_LICENSES.md", "RapidOCR-LICENSE.txt", "ONNXRuntime-LICENSE.txt"):
        shutil.copy2(ocr_root.parent / "licenses" / name, target / name)
else:
    print("Naiwa OCR runtime missing. Building the Windows OCR only edition.")
