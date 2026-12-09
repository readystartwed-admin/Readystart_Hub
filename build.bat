@echo off
setlocal
cd /d "%~dp0"
if not exist "%~dp0requirements.txt" (
  echo [!] requirements.txt not found in %~dp0
  echo     If you opened build.bat inside a ZIP file, extract the ZIP first.
  echo     Or run: C:\Users\%USERNAME%\Documents\WorkManager\build.bat
  pause
  exit /b 1
)
echo ============================================
echo  Nexus build -> Setup.exe
echo ============================================

set "PY="
where py >nul 2>nul && set "PY=py -3"
if defined PY goto :havepy
where python >nul 2>nul && python -c "import sys" >nul 2>nul && set "PY=python"
if defined PY goto :havepy

echo Python not found. Installing Python 3.12 with winget...
winget install -e --id Python.Python.3.12 --source winget --scope user --accept-package-agreements --accept-source-agreements
set "PATH=%LOCALAPPDATA%\Programs\Python\Python312;%LOCALAPPDATA%\Programs\Python\Python312\Scripts;%PATH%"
python -c "import sys" >nul 2>nul && set "PY=python"
if defined PY goto :havepy
echo.
echo [!] Automatic install failed. Please install Python 3.12 from
echo     https://www.python.org/downloads/windows/
echo     (check "Add python.exe to PATH"), then run build.bat again.
pause
exit /b 1

:havepy
echo Using: %PY%
if not exist .venv\Scripts\python.exe (
  %PY% -m venv .venv || goto :fail
)
set "VPY=.venv\Scripts\python.exe"
%VPY% -m pip install --upgrade pip >nul
%VPY% -m pip install -r requirements.txt || goto :fail
%VPY% -m pip install -r requirements-vectorflow.txt || goto :fail
%VPY% -m PyInstaller --noconfirm --clean Nexus.spec || goto :fail
%VPY% -m PyInstaller --noconfirm --clean ReadystartHub.spec || goto :fail
%VPY% -m PyInstaller --noconfirm --clean VectorFlow.spec || goto :fail

rem ---------- Make installer (Setup.exe) with Inno Setup ----------
for /f "usebackq delims=" %%v in (`%VPY% -c "from app.version import VERSION; print(VERSION)"`) do set "APPVER=%%v"
for /f "usebackq delims=" %%v in (`%VPY% -c "from hub.version import VERSION; print(VERSION)"`) do set "HUBVER=%%v"
for /f "usebackq delims=" %%v in (`%VPY% -c "from vectorflow.version import VERSION; print(VERSION)"`) do set "VFVER=%%v"
call :findiscc
if not defined ISCC (
  echo Inno Setup not found. Installing with winget...
  winget install -e --id JRSoftware.InnoSetup --source winget --scope user --accept-package-agreements --accept-source-agreements
  call :findiscc
)
if not defined ISCC (
  winget install -e --id JRSoftware.InnoSetup --source winget --accept-package-agreements --accept-source-agreements
  call :findiscc
)
if not defined ISCC (
  echo.
  echo [!] Inno Setup could not be installed automatically.
  echo     Download: https://jrsoftware.org/isdl.php  then run build.bat again.
  echo     The program itself was built: %cd%\dist\Nexus.exe
  explorer dist
  pause
  exit /b 1
)
"%ISCC%" /Q /DAppVersion=%APPVER% installer\Nexus.iss || goto :fail
"%ISCC%" /Q /DAppVersion=%HUBVER% installer\ReadystartHub.iss || goto :fail
"%ISCC%" /Q /DAppVersion=%VFVER% installer\VectorFlow.iss || goto :fail

echo.
echo ============================================
echo  Done:  %cd%\dist\Nexus_Setup_v%APPVER%.exe
echo         %cd%\dist\ReadystartHub_Setup_v%HUBVER%.exe
echo         %cd%\dist\VectorFlow_Setup_v%VFVER%.exe
echo  Double-click the Setup file to install.
echo ============================================
explorer dist
pause
exit /b 0

:findiscc
set "ISCC="
for %%p in ("%LOCALAPPDATA%\Programs\Inno Setup 7\ISCC.exe" "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" "%ProgramFiles(x86)%\Inno Setup 7\ISCC.exe" "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" "%ProgramFiles%\Inno Setup 7\ISCC.exe" "%ProgramFiles%\Inno Setup 6\ISCC.exe") do (
  if not defined ISCC if exist %%p set "ISCC=%%~p"
)
if not defined ISCC for /f "delims=" %%i in ('where ISCC.exe 2^>nul') do if not defined ISCC set "ISCC=%%i"
exit /b 0

:fail
echo.
echo [!] Build failed. See messages above.
pause
exit /b 1
