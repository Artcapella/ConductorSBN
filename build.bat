@echo off
setlocal
cd /d "%~dp0"

echo ============================================================
echo  ConductorSBN – Build EXE
echo ============================================================

REM ── 1. Activate the project venv ────────────────────────────
if exist ".venv\Scripts\activate.bat" (
    call .venv\Scripts\activate.bat
) else (
    echo [WARN] No .venv found – using system Python.
)

REM ── 2. Verify Python + reinstall numpy to ensure .pyd versions match ────
echo [*] Python version:
python --version
echo [*] Reinstalling numpy to ensure .pyd files match this Python version...
python -m pip install --quiet --force-reinstall numpy
echo [*] Checking PyInstaller...
python -m pip install --quiet --upgrade pyinstaller
if errorlevel 1 (
    echo [ERROR] Failed to install PyInstaller.
    pause & exit /b 1
)

REM ── 3. Clean previous build artefacts ───────────────────────
echo [*] Cleaning previous build...
REM  Use PowerShell Remove-Item -Force so that read-only / locked files
REM  (e.g. font files held by Windows Font Cache) are forcibly released
REM  before PyInstaller tries to overwrite them.
if exist build (
    powershell -NoProfile -Command "Remove-Item -Path 'build' -Recurse -Force -ErrorAction SilentlyContinue"
)
if exist dist (
    powershell -NoProfile -Command "Remove-Item -Path 'dist' -Recurse -Force -ErrorAction SilentlyContinue"
)
REM  If PowerShell couldn't fully remove dist (rare – file still in use),
REM  move it aside so PyInstaller gets a clean output path.
if exist dist (
    echo [WARN] Could not fully remove dist\, renaming to dist_old...
    if exist dist_old (
        powershell -NoProfile -Command "Remove-Item -Path 'dist_old' -Recurse -Force -ErrorAction SilentlyContinue"
    )
    rename dist dist_old
)

REM ── 4. Run PyInstaller ──────────────────────────────────────
echo [*] Building – this may take several minutes...
pyinstaller --noconfirm conductor.spec
if errorlevel 1 (
    echo.
    echo [ERROR] Build failed. See output above for details.
    echo         Tip: temporarily set  console=True  in conductor.spec
    echo         to see runtime errors on first launch.
    pause & exit /b 1
)

REM ── 5. Done ─────────────────────────────────────────────────
echo.
echo ============================================================
echo  Build complete!
echo  Output: dist\ConductorSBN\ConductorSBN.exe
echo  Distribute the entire  dist\ConductorSBN\  folder.
echo ============================================================
pause
