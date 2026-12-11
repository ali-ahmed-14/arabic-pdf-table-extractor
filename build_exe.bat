@echo off
chcp 65001 > nul
cd /d "%~dp0"
echo ====================================================
echo  Building Dhamar PDF Records Extractor (.EXE)
echo ====================================================

if not exist ".venv\Scripts\pyinstaller.exe" (
    echo [ERROR] PyInstaller not found in .venv. Run install_windows.bat first.
    pause
    exit /b 1
)

echo [1/3] Generating app_icon.ico from app_icon.png/svg if needed...
".venv\Scripts\python.exe" -c "from pathlib import Path; from PIL import Image; png=Path('assets/icons/app_icon.png'); ico=Path('assets/icons/app_icon.ico'); png.exists() and Image.open(png).save(ico, format='ICO', sizes=[(256,256),(128,128),(64,64),(32,32),(16,16)])"

echo [2/3] Cleaning previous build folders...
if exist "build" rmdir /s /q "build"
if exist "dist\DhamarPDFExtractor" rmdir /s /q "dist\DhamarPDFExtractor"

set ICON_ARG=
if exist "assets\icons\app_icon.ico" (
    set ICON_ARG=--icon "assets\icons\app_icon.ico"
)

echo [3/3] Running PyInstaller (--onedir portable bundle)...
".venv\Scripts\pyinstaller.exe" ^
    --noconfirm ^
    --clean ^
    --onedir ^
    --windowed ^
    --name "DhamarPDFExtractor" ^
    %ICON_ARG% ^
    --add-data "config;config" ^
    --add-data "assets;assets" ^
    --hidden-import "pypdf" ^
    --hidden-import "pdfplumber" ^
    --hidden-import "arabic_reshaper" ^
    --hidden-import "bidi.algorithm" ^
    --hidden-import "rapidfuzz" ^
    --hidden-import "cv2" ^
    --collect-all "pdfplumber" ^
    main.py

if errorlevel 1 (
    echo [ERROR] PyInstaller build failed!
    pause
    exit /b 1
)

if not exist "dist\DhamarPDFExtractor\output" mkdir "dist\DhamarPDFExtractor\output"
if not exist "dist\DhamarPDFExtractor\logs" mkdir "dist\DhamarPDFExtractor\logs"
if not exist "dist\DhamarPDFExtractor\temp" mkdir "dist\DhamarPDFExtractor\temp"
if not exist "dist\DhamarPDFExtractor\config" mkdir "dist\DhamarPDFExtractor\config"
copy /Y "config\settings.json" "dist\DhamarPDFExtractor\config\settings.json" > nul

echo.
echo [SUCCESS] Portable EXE built at:
echo   dist\DhamarPDFExtractor\DhamarPDFExtractor.exe
echo.
