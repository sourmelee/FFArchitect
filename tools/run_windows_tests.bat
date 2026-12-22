@echo off
rem FFArchitect local Windows test run: both installed Pythons, log in local\windows-tests.log.
cd /d "%~dp0.."
if not defined FFORACLE_DIR if exist "%CD%\..\FFOracle\ffd" set FFORACLE_DIR=%CD%\..\FFOracle
if not defined FFORACLE_DIR set FFORACLE_DIR=%CD%\..\Python
set FFARCHITECT_TEST_TIMEOUT=300
set LOG=local\windows-tests.log
echo FFArchitect Windows test run %DATE% %TIME% > %LOG%
ver >> %LOG%
py -0p >> %LOG% 2>&1
echo ==== Python 3.11 ==== >> %LOG%
py -3.11 -c "import sys,tkinter,PIL,numpy;print(sys.version,tkinter.TkVersion,PIL.__version__,numpy.__version__)" >> %LOG% 2>&1
py -3.11 -B tools\run_ci_tests.py >> %LOG% 2>&1
echo exit 3.11 %ERRORLEVEL% >> %LOG%
echo ==== Python 3.12 ==== >> %LOG%
py -3.12 -c "import sys,tkinter,PIL,numpy;print(sys.version,tkinter.TkVersion,PIL.__version__,numpy.__version__)" >> %LOG% 2>&1
py -3.12 -B tools\run_ci_tests.py >> %LOG% 2>&1
echo exit 3.12 %ERRORLEVEL% >> %LOG%
echo done >> %LOG%
