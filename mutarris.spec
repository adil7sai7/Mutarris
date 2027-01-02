# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for المُطَرِّس (Mutarris) — Windows, Linux & macOS portable build."""

import os
import sys
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

block_cipher = None

project_root = os.path.abspath(SPECPATH)

# Only the 5 approved fonts + icon + style_engine JSON calibration data are bundled.
# Large ONNX models (~730 MB) are placed next to the executable so builds stay fast.
datas = [
    (os.path.join(project_root, "mutarris_icon.png"), "."),
    (os.path.join(project_root, "fonts"), "fonts"),
    (os.path.join(project_root, "ocr_assets"), "ocr_assets"),
    (os.path.join(project_root, "style_engine", "golden_corpus_185_187.json"), "style_engine"),
    (os.path.join(project_root, "style_engine", "qt_font_calibration.json"), "style_engine"),
]

if sys.platform == "win32" and os.path.exists(os.path.join(project_root, "mutarris_icon.ico")):
    datas.append((os.path.join(project_root, "mutarris_icon.ico"), "."))

# pykakasi & sudachipy need their bundled Japanese dictionary data files
datas += collect_data_files("pykakasi")
datas += collect_data_files("sudachipy")
datas += collect_data_files("sudachidict_core")
try:
    datas += collect_data_files("rapidocr_onnxruntime")
except Exception:
    pass
try:
    datas += collect_data_files("wordninja")
except Exception:
    pass

hiddenimports = [
    "pykakasi",
    "jaconv",
    "sudachipy",
    "sudachidict_core",
    "pytoshop",
    "pytoshop.codecs",
    "packbits",
    "onnxruntime",
    "PyQt5.QtSvg",
    "PyQt5.QtNetwork",
    "style_engine",
    "style_engine.arabic_style_brain",
    "advanced_tools",
    "ai_runtime",
    "ai_region_tools",
    "api_translator",
    "help_guide",
    "idml_importer",
    "project_manager",
    "psd_exporter",
    "script_parser",
    "subtitle_aligner",
    "ui_theme",
    "updater",
    "onboarding_tour",
    "rapidocr_onnxruntime",
    "wordninja",
    "cleaner",
]

excludes = [
    "_private_creator",
    "creator_bridge",
    "tkinter",
    "matplotlib",
    "scipy",
    "pytest",
    "IPython",
    "notebook",
    "PyQt5.QtWebEngine",
    "PyQt5.QtWebEngineCore",
    "PyQt5.QtWebEngineWidgets",
    "PyQt5.QtQuick",
    "PyQt5.QtQml",
    "PyQt5.QtMultimedia",
    "PyQt5.QtMultimediaWidgets",
]

exe_icon = (
    os.path.join(project_root, "mutarris_icon.ico")
    if (sys.platform == "win32" and os.path.exists(os.path.join(project_root, "mutarris_icon.ico")))
    else None
)

# Collect ONNX Runtime native libraries explicitly so Windows & Linux portable builds stay complete.
extra_binaries = collect_dynamic_libs("onnxruntime")
if sys.platform == "win32":
    sys32 = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
    for dll_name in (
        "msvcp140.dll",
        "msvcp140_1.dll",
        "msvcp140_2.dll",
        "vcruntime140.dll",
        "vcruntime140_1.dll",
    ):
        dll_path = os.path.join(sys32, dll_name)
        if os.path.exists(dll_path):
            extra_binaries.append((dll_path, "."))

a = Analysis(
    ["mutarris.py"],
    pathex=[project_root],
    binaries=extra_binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Mutarris",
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
    icon=exe_icon,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Mutarris",
)

if sys.platform == "darwin":
    mac_icon = (
        os.path.join(project_root, "mutarris_icon.icns")
        if os.path.exists(os.path.join(project_root, "mutarris_icon.icns"))
        else None
    )
    _app_ver = os.environ.get("MUTARRIS_VERSION", "1.0.13").lstrip("vV") or "1.0.13"
    app = BUNDLE(
        coll,
        name="Mutarris.app",
        icon=mac_icon,
        bundle_identifier="com.adil7sai.mutarris",
        info_plist={
            "CFBundleDisplayName": "المُطَرِّس",
            "CFBundleShortVersionString": _app_ver,
            "CFBundleVersion": _app_ver,
            "NSHighResolutionCapable": True,
        },
    )
