@echo off
rem Starts Keep Remote Mods in the background, then starts Dirt Town through Steam.
start "" /min powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%~dp0keep_remote_mods.ps1"
start "" "steam://rungameid/5275590"
