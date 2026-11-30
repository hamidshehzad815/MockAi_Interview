# PyInstaller recipe for the desktop app. Build with scripts/build_desktop.sh, or from
# backend/: uv run --extra desktop pyinstaller --noconfirm packaging/mock_interviewer.spec
# (build the screens first: npm run build in frontend/).
import re
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

BACKEND = Path(SPECPATH).parent  # noqa: F821 (set by PyInstaller)
REPO = BACKEND.parent
PACKAGING = BACKEND / "packaging"
APP_NAME = "Mock Interviewer"
FRONTEND_DIST = REPO / "frontend" / "dist"
VERSION = re.search(r'__version__ = "([^"]+)"', (BACKEND / "app" / "__init__.py").read_text())[1]

if not (FRONTEND_DIST / "index.html").is_file():
    raise SystemExit("Build the screens first: cd frontend && npm install && npm run build")

datas = [(str(FRONTEND_DIST), "frontend_dist")]
datas += [(str(p), "app/prompts") for p in (BACKEND / "app" / "prompts").glob("*.md")]
datas += [(str(p), "app/topics/guides") for p in (BACKEND / "app" / "topics" / "guides").glob("*.md")]
datas += collect_data_files("rapidocr")  # the offline OCR models and their settings

hiddenimports = ["app.main"] + collect_submodules("uvicorn") + collect_submodules("app")

a = Analysis(  # noqa: F821
    [str(BACKEND / "app" / "desktop.py")],
    pathex=[str(BACKEND)],
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "pytest", "IPython", "matplotlib"],
    noarchive=False,
)
pyz = PYZ(a.pure)  # noqa: F821
exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_NAME,
    console=False,
    icon=str(PACKAGING / ("icon.ico" if sys.platform == "win32" else "icon.icns")),
)
coll = COLLECT(exe, a.binaries, a.datas, name=APP_NAME)  # noqa: F821

if sys.platform == "darwin":
    app = BUNDLE(  # noqa: F821
        coll,
        name=f"{APP_NAME}.app",
        icon=str(PACKAGING / "icon.icns"),
        bundle_identifier="org.aimockinterviewer.desktop",
        info_plist={
            "CFBundleName": APP_NAME,
            "CFBundleDisplayName": APP_NAME,
            "CFBundleShortVersionString": VERSION,
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "11.0",
        },
    )
