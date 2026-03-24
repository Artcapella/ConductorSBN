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

REM ── 2. Install / upgrade PyInstaller inside the venv ────────
echo [*] Checking PyInstaller...
python -m pip install --quiet --upgrade pyinstaller
if errorlevel 1 (
    echo [ERROR] Failed to install PyInstaller.
    pause & exit /b 1
)

REM ── 3. Clean previous build artefacts ───────────────────────
echo [*] Cleaning previous build...
if exist build   rmdir /s /q build
if exist dist    rmdir /s /q dist

REM ── 4. Run PyInstaller ──────────────────────────────────────
echo [*] Building – this may take several minutes...
pyinstaller conductor.spec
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
