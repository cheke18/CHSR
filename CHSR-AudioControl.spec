# -*- mode: python ; coding: utf-8 -*-
# Carpeta con el .exe (sin consola) y sus librerías en _internal: así no se descomprime
# nada en la carpeta temporal de Windows al abrirlo.
# pyinstaller --noconfirm --clean CHSR-AudioControl.spec

a = Analysis(
    ['main.py'],
    datas=[('chsr/presets/defaults', 'chsr/presets/defaults')],
    excludes=['pytest', 'tkinter'],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='CHSR-AudioControl',
    console=False,          # --noconsole: nunca abre una ventana de CMD
    upx=False,
    icon='assets/chsr.ico',
    version='version_info.txt',
)
COLLECT(exe, a.binaries, a.datas, name='CHSR-AudioControl', upx=False)
