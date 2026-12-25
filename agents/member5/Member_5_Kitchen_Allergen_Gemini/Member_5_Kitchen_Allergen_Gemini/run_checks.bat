@echo off
cd /d "%~dp0"
python -m unittest discover -s tests -v || exit /b 1
python -m scripts.gemini_mock_check || exit /b 1
echo.
echo Offline checks completed. Live Gemini and full team pipeline are NOT tested here.
