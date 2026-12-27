# -*- mode: python ; coding: utf-8 -*-
import os
import platform
import sys
from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata
from markitdowngui.build_config import build_datas, build_excludes, build_hiddenimports
from markitdowngui import __version__

hiddenimports = build_hiddenimports(collect_submodules, warn=print)
datas = build_datas(collect_data_files, warn=print)
datas += copy_metadata("pymupdf") + copy_metadata("tqdm")
excludes = build_excludes()
binaries = []
if sys.platform == "darwin":
    from pathlib import Path
    from markitdowngui.core.readers import build_vision

    vision = Path(workpath) / "vision-reader"
    build_vision(vision)
    binaries.append((str(vision), "markitdowngui/resources/readers"))

a = Analysis(
    ["markitdowngui/main.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=1,
)

if sys.platform == "darwin" and platform.machine() == "arm64":
    from markitdowngui.build_config import keep_macos_arm64_file

    a.binaries = [item for item in a.binaries if keep_macos_arm64_file(item[0])]
    a.datas = [item for item in a.datas if keep_macos_arm64_file(item[0])]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="MarkItDown",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=os.path.abspath("markitdowngui/resources/markitdown-gui.ico"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="MarkItDown",
)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="MarkItDown.app",
        icon=os.path.abspath("markitdowngui/resources/markitdown-gui.icns"),
        bundle_identifier="com.imadreamerboy.markitdown-gui",
        info_plist={
            "CFBundleName": "MarkItDown",
            "CFBundleDisplayName": "MarkItDown",
            "CFBundleShortVersionString": __version__,
            "CFBundleVersion": __version__,
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "14.4",
        },
    )
