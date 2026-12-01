# PyInstaller build specification for OpenSEM-Studio (one-folder build).
# Copyright (C) 2026 Tihomir Veselinović - GPL-3.0-or-later
import os
from PyInstaller.utils.hooks import collect_submodules

root = os.path.abspath(os.path.join(SPECPATH, ".."))
icon = os.path.join(root, "opensem", "resources", "opensem.ico")

a = Analysis(
    [os.path.join(root, "run_opensem.py")],
    pathex=[root],
    datas=[
        (os.path.join(root, "opensem", "r"), "opensem/r"),
        (os.path.join(root, "opensem", "resources"), "opensem/resources"),
        (os.path.join(root, "examples"), "examples"),
        (os.path.join(root, "LICENSE"), "."),
    ],
    hiddenimports=collect_submodules("pyreadstat") + ["openpyxl"],
    excludes=["tkinter", "matplotlib", "IPython", "pytest", "scipy", "PIL", "lxml"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="OpenSEM-Studio",
    icon=icon if os.path.isfile(icon) else None,
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="OpenSEM-Studio", upx=False)
