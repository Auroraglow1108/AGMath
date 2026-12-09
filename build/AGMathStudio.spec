from pathlib import Path
# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all, collect_data_files
import ssl,sys

root = Path(SPECPATH).resolve().parent
assets = root / 'assets'
datas = collect_data_files('ziamath') + collect_data_files('latex2mathml')
datas += [(str(entry), 'assets' if entry.is_file() else 'assets/' + entry.name)
          for entry in assets.iterdir() if not entry.name.startswith('.')]

# This Python distribution's SSLContext loads its rejection policy from beside
# ssl.py. Preserve that resource in the frozen module directory as well.
ssl_policy=Path(ssl.__file__).parent/'codex-rejected-cas.pem'
if ssl_policy.is_file():datas.append((str(ssl_policy),'.'))
binaries = []
hiddenimports = ['local_ocr']
tmp_ret = collect_all('rapidocr_onnxruntime')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('onnxruntime')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]


a = Analysis(
    [str(root / 'source/app.py')],
    pathex=[str(root / 'source')],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['PySide6.QtWebEngineCore', 'matplotlib', 'pandas', 'scipy'],
    noarchive=False,
    optimize=0,
)
# Qt uses Windows system ICU. PATH's Poppler ICU has renamed symbols and is incompatible.
a.binaries = [entry for entry in a.binaries if Path(entry[0]).name.lower() not in {'icuuc.dll', 'icudt78.dll'}]
# Use the SSL DLLs shipped with this Python runtime, not unrelated PATH tools.
python_dlls=Path(sys.base_prefix)/'DLLs'
a.binaries=[(name,str(python_dlls/Path(name).name),kind) if Path(name).name.lower() in {'libssl-3-x64.dll','libcrypto-3-x64.dll'} and (python_dlls/Path(name).name).is_file() else (name,source,kind) for name,source,kind in a.binaries]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='AGMath',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=[str(assets / 'icon.ico')],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='AGMath',
)
