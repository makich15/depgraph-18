@echo off
setlocal
cd /d "%~dp0"
set "PYTHONPATH=%CD%\src"
where py >nul 2>nul
if %errorlevel%==0 (
    py -3 -m unittest discover -s tests -v
) else (
    where python >nul 2>nul
    if errorlevel 1 (
        echo Python 3 was not found. Install Python and add it to PATH.
        pause
        exit /b 1
    )
    python -m unittest discover -s tests -v
)
set "RESULT=%errorlevel%"
if not "%RESULT%"=="0" (
    echo Tests failed.
) else (
    echo All tests passed.
)
pause
exit /b %RESULT%
