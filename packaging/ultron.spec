import os

from PyInstaller.utils.hooks import collect_all

ROOT = os.path.dirname(SPECPATH)
datas, binaries, hiddenimports = [], [], ["ultron.ui.pill", "tkinter"]
for package in ("google.genai", "langgraph", "langgraph.checkpoint.sqlite", "langchain", "langfuse",
                "vosk", "sounddevice", "uiautomation", "comtypes", "pyperclip", "send2trash", "websocket"):
    try:
        d, b, h = collect_all(package)
    except Exception:
        continue
    datas += d
    binaries += b
    hiddenimports += h

a = Analysis([os.path.join(SPECPATH, "launcher.py")], pathex=[ROOT], binaries=binaries, datas=datas,
             hiddenimports=hiddenimports, excludes=["pytest"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Ultron", console=True, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="Ultron")
