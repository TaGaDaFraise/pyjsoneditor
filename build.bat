@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"

:: ── Read version from version.py ──────────────────────────────────────────
for /f "tokens=*" %%v in ('python -c "from version import APP_VERSION; print(APP_VERSION)"') do set VERSION=%%v
if "!VERSION!"=="" (
    echo ERROR: Could not read APP_VERSION from version.py
    exit /b 1
)

set RELEASE_DIR=release_v_!VERSION!

echo.
echo  pyJsonEditor v!VERSION!  --^>  !RELEASE_DIR!\pyJsonEditor.exe
echo.

:: ── Build with PyInstaller ────────────────────────────────────────────────
pyinstaller pyJsonEditor.spec --noconfirm --distpath "!RELEASE_DIR!" --workpath "build"

if !ERRORLEVEL! neq 0 (
    echo.
    echo ERROR: PyInstaller failed  ^(see output above^)
    exit /b 1
)

:: ── Clean intermediate build artefacts ────────────────────────────────────
if exist build rmdir /s /q build

echo.
echo  Build complete:  !RELEASE_DIR!\pyJsonEditor.exe
echo.
endlocal
