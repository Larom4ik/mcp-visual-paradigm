@echo off
echo ==========================================================
echo Installing Universal MCP Visual Paradigm Plugin...
echo Supports Visual Paradigm 14.x - 18.x+ (CE/SE/PE/EE)
echo ==========================================================

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0plugin\build.ps1" -Deploy

if %ERRORLEVEL% EQU 0 (
    echo.
    echo ==========================================================
    echo SUCCESS: Universal plugin installed!
    echo Restart Visual Paradigm to activate the MCP menu/ribbon.
    echo ==========================================================
) else (
    echo.
    echo [ERROR] Installation failed. Please check the output above.
)
pause
