@echo off
title Compilando Carteirinha Dock (uma unica vez)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Compilar-Exe.ps1"
echo.
echo Se deu erro, tire uma foto desta janela e envie no chat.
pause
