"""يبني المثبّت النهائي ``release\AH-CODE-Setup-<الإصدار>.exe`` (Inno Setup 6) من حزمة PyInstaller.

    python tools/build_installer.py            # يبني الـexe أوّلًا ثم المثبّت
    python tools/build_installer.py --skip-exe # يعيد المثبّت فقط من الحزمة الموجودة

مجلّد ``release`` مستثنى من GitHub (المثبّت لا يُرفع).
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import APP_VERSION  # noqa: E402

ISCC_CANDIDATES = [
    Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe",
    Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
    Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
]


def find_iscc() -> Path:
    for p in ISCC_CANDIDATES:
        if p.exists():
            return p
    raise SystemExit("لم أجد Inno Setup 6 (ISCC.exe).")


def main() -> int:
    if "--skip-exe" not in sys.argv:
        rc = subprocess.call([sys.executable, str(ROOT / "tools" / "build_exe.py")], cwd=ROOT)
        if rc != 0:
            return rc
    (ROOT / "release").mkdir(exist_ok=True)
    cmd = [str(find_iscc()), f"/DMyAppVersion={APP_VERSION}", str(ROOT / "installer" / "AH-CODE.iss")]
    print(" ".join(cmd))
    rc = subprocess.call(cmd, cwd=ROOT / "installer")
    if rc == 0:
        out = ROOT / "release" / f"AH-CODE-Setup-{APP_VERSION}.exe"
        print(f"تمّ: {out}  ({out.stat().st_size / 1_048_576:,.0f} م.ب)")
    return rc


if __name__ == "__main__":
    sys.exit(main())
