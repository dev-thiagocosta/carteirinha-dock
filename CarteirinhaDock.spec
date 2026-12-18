# PyInstaller: gera dist/CarteirinhaDock/CarteirinhaDock.exe (sem console)
# Uso no Windows:  py -m PyInstaller CarteirinhaDock.spec
from pathlib import Path

base = Path(SPECPATH)

datas = [(str(base / "config.json"), "."), (str(base / "icone.png"), ".")]
if (base / "tessdata").exists():
    datas.append((str(base / "tessdata"), "tessdata"))
if (base / "tesseract").exists():
    datas.append((str(base / "tesseract"), "tesseract"))

a = Analysis(
    [str(base / "dock.py")],
    pathex=[str(base)],
    binaries=[],
    datas=datas,
    hiddenimports=["pynput.keyboard._win32", "pynput.mouse._win32"],
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [], exclude_binaries=True,
    name="CarteirinhaDock",
    debug=False, strip=False, upx=False,
    console=False,          # sem terminal, sem .bat
    icon=str(base / "icone.ico"),
    disable_windowed_traceback=False,
)
coll = COLLECT(
    exe, a.binaries, a.datas,
    strip=False, upx=False,
    name="CarteirinhaDock",
)
