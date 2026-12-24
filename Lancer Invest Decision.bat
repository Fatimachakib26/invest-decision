@echo off
rem Double-cliquez pour ouvrir Invest Decision. La premiere fois : installation automatique.
chcp 65001 >nul
title Invest Decision
cd /d "%~dp0"
set "PYTHONUTF8=1"
where py >nul 2>nul
if errorlevel 1 (python lancer.py %*) else (py -3 lancer.py %*)
if errorlevel 1 pause
