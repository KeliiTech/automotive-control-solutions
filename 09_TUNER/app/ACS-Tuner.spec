# PyInstaller spec — ACS Tuner desktop app (one-folder build).
# Build from the 09_TUNER directory:
#   .venv/bin/pyinstaller --noconfirm app/ACS-Tuner.spec
# Output: dist/ACS-Tuner/ with the executable plus src/, ui/, packs/
# alongside it (the app locates its tree in dev and packaged layouts).
from pathlib import Path

TUNER = Path(SPECPATH).parent

a = Analysis(
    [str(TUNER / "app" / "acs_app.py")],
    pathex=[str(TUNER / "src"), str(TUNER / "app")],
    binaries=[],
    datas=[
        (str(TUNER / "src"), "src"),
        (str(TUNER / "ui"), "ui"),
        (str(TUNER / "packs"), "packs"),
        (str(TUNER / "app" / "README_APP.md"), "app"),
    ],
    hiddenimports=["acs_tuner", "acs_tuner.checksum", "acs_tuner.definitions",
                   "acs_tuner.dump", "acs_tuner.engines", "acs_tuner.identity",
                   "acs_tuner.plugins", "acs_tuner.transport", "corpus",
                   "webbrowser", "http.server", "socketserver"],
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="ACS-Tuner",
          console=False)
coll = COLLECT(exe, a.binaries, a.datas, name="ACS-Tuner")
