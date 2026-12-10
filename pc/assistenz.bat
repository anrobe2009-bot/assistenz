@echo off
rem Startet die Assistenz unter Windows aus dem Ordner dieser Datei.
rem Erwartet eine virtuelle Umgebung .venv im selben Ordner.
cd /d "%~dp0"
start "" ".venv\Scripts\pythonw.exe" "assi.py"
