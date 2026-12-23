# Building the Windows executable

The executable must be built on Windows. The result is a folder build (`dist/Ultron/Ultron.exe`) rather than a single file, because Ultron starts its overlay as a second process of the same program and a single-file build would unpack twice and start slowly.

## Local build

```powershell
pip install -r requirements.txt
python scripts/build_exe.py --with-model
```

or double-click `build_exe.bat`. Output:

- `dist/Ultron/Ultron.exe` with `.env.example`, `README.md`, `LICENSE` and the wake-word model in `models/`
- `dist/Ultron-windows.zip` ready to share

Without `--with-model` the build copies a local `models/` folder if you have one.

## Running the executable

1. Unzip anywhere.
2. Copy `.env.example` to `.env` next to `Ultron.exe` and set `GEMINI_API_KEY`.
3. Run `Ultron.exe` from a terminal or double-click it. It opens a console window with the structured status output.

Running Python code through Ultron needs Python on PATH, because the executable cannot run scripts itself.

## Notes

- Antivirus tools sometimes flag PyInstaller programs, more so for software that controls input. Sign the executable for public distribution.
- Never bundle your own `.env`.
