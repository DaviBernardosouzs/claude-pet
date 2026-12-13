@echo off
rem Instalador do claude-pet para Windows: de dois cliques neste arquivo (ele chama o PowerShell sem precisar mudar a politica de execucao).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install-windows.ps1" %*
if not defined CI pause
