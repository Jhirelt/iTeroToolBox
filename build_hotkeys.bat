@echo off
echo.
echo  iTero Hotkeys - Building standalone companion app
echo  ===================================================
echo.

echo [1/4] Installing dependencies from requirements.txt...
python -m pip install -r requirements.txt --quiet
if errorlevel 1 (
    echo ERROR: Failed to install one or more requirements.txt packages
    pause
    exit /b 1
)

echo [2/4] Verifying pyinstaller...
python -c "import PyInstaller; print('PyInstaller OK:', PyInstaller.__version__)"
if errorlevel 1 (
    echo ERROR: PyInstaller not installed correctly
    pause
    exit /b 1
)

echo [3/4] Building executable...
REM Same recipe as build.bat (see that file for why each flag is there),
REM just pointed at the small itero_hotkeys.py/.html pair instead of the
REM full app, with its own --distpath so it lands in dist\iTeroHotkeys
REM instead of mixing into dist\ alongside the main exe. Vendor/ (bundled
REM AutoHotkey) is required here too — backend.py's hotkey "type text"
REM path shells out to it. data/ and Catalog/ aren't needed (nothing in
REM this app ever reads them) so they're left out to keep the build a bit
REM leaner than the full app's.
python -c "import PyInstaller.__main__; PyInstaller.__main__.run(['--onefile','--windowed','--name','iTero_Hotkeys','--distpath','dist\\iTeroHotkeys','--icon','Reference\iterologo2.ico','--add-data','itero_hotkeys.html;.','--add-data','Reference;Reference','--add-data','Vendor;Vendor','--hidden-import','webview','--hidden-import','win32api','--hidden-import','win32con','--hidden-import','win32crypt','--hidden-import','winreg','--hidden-import','psutil','--exclude-module','PyQt5','--exclude-module','PyQt6','--exclude-module','PySide2','--exclude-module','PySide6','--exclude-module','gi','itero_hotkeys.py'])"

echo [4/4] Checking output...
if exist "dist\iTeroHotkeys\iTero_Hotkeys.exe" (
    echo.
    echo  BUILD COMPLETE
    echo  Output: dist\iTeroHotkeys\iTero_Hotkeys.exe
    echo  This single exe is self-contained — copy it anywhere and run it,
    echo  no Python or pip install needed on the target PC.
    echo.
) else (
    echo.
    echo  BUILD FAILED - check output above
    echo.
)
pause
