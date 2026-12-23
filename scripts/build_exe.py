import argparse
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODEL_URL = "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip"


def main():
    parser = argparse.ArgumentParser(description="Build dist/Ultron (Ultron.exe) and dist/Ultron-windows.zip")
    parser.add_argument("--with-model", action="store_true", help="download and bundle the Vosk wake-word model")
    args = parser.parse_args()
    if sys.platform != "win32":
        raise SystemExit("The executable must be built on Windows.")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", str(ROOT / "requirements-build.txt")])
    subprocess.check_call([sys.executable, "-m", "PyInstaller", str(ROOT / "packaging" / "ultron.spec"),
                           "--noconfirm", "--clean", "--distpath", str(ROOT / "dist"), "--workpath", str(ROOT / "build")])
    out = ROOT / "dist" / "Ultron"
    shutil.copy(ROOT / ".env.example", out / ".env.example")
    shutil.copy(ROOT / "README.md", out / "README.md")
    shutil.copy(ROOT / "LICENSE", out / "LICENSE")
    models = out / "models"
    if args.with_model:
        models.mkdir(exist_ok=True)
        archive = ROOT / "build" / "vosk-model.zip"
        urllib.request.urlretrieve(MODEL_URL, archive)
        with zipfile.ZipFile(archive) as z:
            z.extractall(models)
    elif (ROOT / "models").is_dir():
        shutil.copytree(ROOT / "models", models, dirs_exist_ok=True)
    archive = shutil.make_archive(str(ROOT / "dist" / "Ultron-windows"), "zip", ROOT / "dist", "Ultron")
    print(f"Built {out / 'Ultron.exe'}")
    print(f"Archive {archive}")


if __name__ == "__main__":
    main()
