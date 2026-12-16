# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec file for Remove AI Watermarks Studio (--onedir)."""

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_dynamic_libs, collect_submodules

datas = [("gui/assets", "gui/assets")]
binaries = []
hiddenimports = [
    "gui",
    "gui.app",
    "gui.backend",
    "gui.canvas",
    "gui.styles",
    "gui.worker",
    "piexif",
    "cv2",
    "pywt",
    "truststore",
    "huggingface_hub",
    "PIL._tkinter_finder",
]

for pkg in (
    "remove_ai_watermarks",
    "c2pa",
    "onnxruntime",
    "av",
    "portable_ffmpeg",
    "portable_ffmpeg_full",
    "pillow_heif",
):
    try:
        pkg_datas, pkg_bins, pkg_hidden = collect_all(pkg)
        datas += pkg_datas
        binaries += pkg_bins
        hiddenimports += pkg_hidden
    except Exception:
        pass

for pkg in ("certifi", "charset_normalizer"):
    try:
        datas += collect_data_files(pkg)
    except Exception:
        pass

for pkg in ("cv2", "pywt"):
    try:
        binaries += collect_dynamic_libs(pkg)
        hiddenimports += collect_submodules(pkg)
    except Exception:
        pass

a = Analysis(
    ["gui/main.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "matplotlib",
        "scipy",
        "torch",
        "transformers",
        "diffusers",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.QtQuick",
        "PySide6.QtQml",
        "PySide6.Qt3DCore",
        "PySide6.QtMultimedia",
        "pytest",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="RemoveAIWatermarksStudio",
    icon="gui/assets/app_icon.ico",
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
    name="RemoveAIWatermarksStudio",
)
