@echo off
REM Compilation de NEXUS OPTIMIZER : dossier PyInstaller + installateur (si Inno Setup 6 est installe).
REM A lancer sous Windows 64 bits. Sinon, utilisez le workflow GitHub Actions (.github/workflows/build.yml).
setlocal
cd /d "%~dp0"

where python >nul 2>nul || (echo Python 3.12+ introuvable dans le PATH. & exit /b 1)

if not exist .venv (
    python -m venv .venv || exit /b 1
)
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip || exit /b 1
python -m pip install -r requirements.txt || exit /b 1

if not exist resources\icons\nexus.ico python tools\make_icon.py

echo === Tests automatises ===
python -m unittest discover -s tests -t . || (echo Les tests ont echoue. Compilation annulee. & exit /b 1)

for /f %%v in ('python -c "from nexus import __version__; print(__version__)"') do set NEXUS_VERSION=%%v

echo === Compilation PyInstaller (dossier dist\NEXUS_OPTIMIZER) ===
pyinstaller --noconfirm --clean --onedir --windowed ^
  --name NEXUS_OPTIMIZER ^
  --icon resources\icons\nexus.ico ^
  --add-data "resources;resources" ^
  --add-data "config;config" ^
  --exclude-module tkinter ^
  --paths . ^
  --collect-submodules nexus ^
  main.py || exit /b 1

echo === Test de demarrage de l'executable ===
dist\NEXUS_OPTIMIZER\NEXUS_OPTIMIZER.exe --selftest
if errorlevel 1 (
    echo L'auto-test a echoue :
    type dist\NEXUS_OPTIMIZER\selftest.txt
    exit /b 1
)
del dist\NEXUS_OPTIMIZER\selftest.txt

echo === Installateur (Inno Setup) ===
set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" (
    echo Inno Setup 6 introuvable : installez-le depuis https://jrsoftware.org/isdl.php puis relancez build.bat.
    echo Le programme seul est disponible dans dist\NEXUS_OPTIMIZER\NEXUS_OPTIMIZER.exe
    exit /b 0
)
"%ISCC%" /DMyAppVersion=%NEXUS_VERSION% installer\nexus.iss || exit /b 1

echo.
echo Termine : dist\installer\NEXUS_OPTIMIZER_Setup_%NEXUS_VERSION%.exe
endlocal
