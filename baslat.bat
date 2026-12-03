@echo off
rem JobMatch'i kurar ve baslatir. Ayrintilar: scripts\baslat.ps1
powershell -ExecutionPolicy Bypass -File "%~dp0scripts\baslat.ps1" %*
