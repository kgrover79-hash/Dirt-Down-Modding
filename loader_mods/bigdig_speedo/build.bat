@echo off
rem Builds mod\bigdig_speedo.dll with the game's Dear ImGui 1.92.9 (docking) and the loader's imconfig.
setlocal
cd /d "%~dp0"
call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" >nul || exit /b 1
set SDK=..\..\reference\modloader_sdk_412\sdk
set IMGUI=..\..\reference\DirtTownModLoader\third_party\imgui-1.92.9-docking
if not exist build mkdir build
cl /nologo /O2 /MT /EHa /std:c++20 /DNDEBUG /W3 /I%SDK% /I%IMGUI% /DIMGUI_USER_CONFIG=\"imconfig_game.h\" ^
   src\speedo.cpp %IMGUI%\imgui.cpp %IMGUI%\imgui_draw.cpp %IMGUI%\imgui_tables.cpp %IMGUI%\imgui_widgets.cpp ^
   /Fobuild\ /LD /Fe:mod\bigdig_speedo.dll /link user32.lib || exit /b 1
del mod\bigdig_speedo.lib mod\bigdig_speedo.exp 2>nul
echo built mod\bigdig_speedo.dll
