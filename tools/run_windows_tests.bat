@echo off
rem FFArchitect local Windows test run: both installed Pythons, log in local\windows-tests.log.
rem The tests run on a hidden desktop, so their windows do not appear. Closing this console stops them.
setlocal
cd /d "%~dp0.."
if not defined FFORACLE_DIR if exist "%CD%\..\FFOracle\ffd" set FFORACLE_DIR=%CD%\..\FFOracle
if not defined FFORACLE_DIR set FFORACLE_DIR=%CD%\..\Python
set FFARCHITECT_TEST_TIMEOUT=600
set LOG=local\windows-tests.log
if not exist local mkdir local
echo FFArchitect tests
echo.
echo They take a few minutes for each Python version and run on a hidden desktop:
echo no test windows should appear, and you can go on working.
echo Close this window to stop them.
echo.
echo FFArchitect Windows test run %DATE% %TIME% > %LOG%
ver >> %LOG%
py -0p >> %LOG% 2>&1
call :run 3.11
call :run 3.12
echo done >> %LOG%
echo.
echo Finished. The log is %CD%\%LOG%
pause
exit /b

:run
echo ==== Python %1 ==== >> %LOG%
py -%1 -c "import sys,tkinter,PIL,numpy;print(sys.version,tkinter.Tcl().eval('info patchlevel'),PIL.__version__,numpy.__version__)" >> %LOG% 2>&1
if errorlevel 1 (
  echo Python %1: not installed, or without Pillow or NumPy. Skipped.
  exit /b
)
echo Python %1: running...
py -%1 -B tools\run_ci_tests.py >> %LOG% 2>&1
set RESULT=%ERRORLEVEL%
echo exit %1 %RESULT% >> %LOG%
if "%RESULT%"=="0" (echo Python %1: passed.) else (echo Python %1: something failed, see the log.)
exit /b
