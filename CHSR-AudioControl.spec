# -*- mode: python ; coding: utf-8 -*-
# Un solo ejecutable sin consola:  pyinstaller --noconfirm --clean CHSR-AudioControl.spec

a = Analysis(
    ['main.py'],
    datas=[('chsr/presets/defaults', 'chsr/presets/defaults')],
    excludes=['pytest', 'tkinter'],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='CHSR-AudioControl',
    console=False,          # --noconsole: nunca abre una ventana de CMD
    upx=False,
    icon='assets/chsr.ico',
    version='version_info.txt',
)
