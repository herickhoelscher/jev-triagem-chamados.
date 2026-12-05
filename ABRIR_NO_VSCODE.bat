@echo off
rem Abre a pasta do projeto (maned-lang-docs) no VS Code.
if exist "%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe" (
  start "" "%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe" "%~dp0."
) else (
  start "" code "%~dp0."
)
