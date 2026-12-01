@echo off
setlocal
cd /d "%~dp0.."
set "VS="
for /f "usebackq delims=" %%i in (`"%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "VS=%%i"
if not defined VS exit /b 1
call "%VS%\VC\Auxiliary\Build\vcvars64.bat"
if errorlevel 1 exit /b 1
pushd _internal
>launcher.rc echo 1 ICON "archive.ico"
rc /nologo /fo launcher.res launcher.rc
if errorlevel 1 exit /b 1
cl /nologo /c /TC /GS- /Od /Zl launcher.c
if errorlevel 1 exit /b 1
link /nologo /SUBSYSTEM:WINDOWS /ENTRY:mainCRTStartup /NODEFAULTLIB /MACHINE:X64 /OUT:"..\Game Archive.exe" launcher.obj launcher.res kernel32.lib user32.lib
if errorlevel 1 exit /b 1
popd
exit /b 0
