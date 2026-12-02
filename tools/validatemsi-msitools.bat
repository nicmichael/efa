@echo off
REM ============================================================================
REM validatemsi-msitools.bat
REM Automated validation of an efa Windows Installer (MSI) package that was built
REM with msitools (windowsmsiinstaller-msitools.sh). Variant of validatemsi.bat.
REM The package is a per-user installation.
REM
REM Usage:
REM   validatemsi-msitools.bat <new.msi> [old.msi | -] [installdir]
REM
REM   new.msi     MSI to validate (required).
REM   old.msi     Optional previous release. If given, it is installed first and
REM               the new MSI is then installed over it (upgrade test).
REM               Use "-" to skip the upgrade test but still set installdir.
REM   installdir  Optional target folder. Default: %LOCALAPPDATA%\efa
REM
REM Test sequence:
REM   1. ICE validation of new.msi (msival2 from the Windows SDK)
REM   2. Silent installation (optionally previous version, then upgrade)
REM   3. Check required files and shortcuts
REM   4. Silent uninstallation and check that the product was removed
REM
REM Exit codes: 0 = all checks passed
REM             1 = at least one check failed
REM             2 = usage or environment error (checked before any change)
REM Logs:       %TEMP%\efa-msi-validation\<timestamp>\
REM
REM Must be run as the normal user who will use efa, NOT from an elevated prompt.
REM Save with Windows line endings (CRLF): cmd.exe parses GOTO/CALL labels
REM less reliably in LF-only files.
REM ============================================================================
setlocal EnableExtensions

REM Exact shortcut file names of the two efa launchers.
REM Why: must match the Shortcut Name attributes in windowsmsiinstaller-msitools.sh
REM (efaBths.lnk, efaBase.lnk). Exact names avoid false matches with unrelated shortcuts.
set "SHORTCUT_BASE=efaBase.lnk"
set "SHORTCUT_BTHS=efaBths.lnk"

REM Files that must exist below the install folder after installation.
REM Why: these are the minimum needed to start efa. A missing file means an incomplete package.
set "REQUIRED_FILES=program\efa.jar program\efahelp.jar program\efa.sec runefa.bat efaBase.bat efaBths.bat"

REM ---- Argument handling -----------------------------------------------------
if "%~1"=="" goto USAGE
set "NEW_MSI=%~f1"
set "OLD_MSI="
REM Why: "-" lets the caller pass an installdir without an upgrade test.
if not "%~2"=="" if not "%~2"=="-" set "OLD_MSI=%~f2"
set "INSTALL_DIR=%~3"
REM Why: default is the per-user default of the package (LocalAppData, no admin rights).
if "%INSTALL_DIR%"=="" set "INSTALL_DIR=%LOCALAPPDATA%\efa"

if not exist "%NEW_MSI%" (
  echo ERROR: MSI not found: "%NEW_MSI%"
  exit /b 2
)
if defined OLD_MSI if not exist "%OLD_MSI%" (
  echo ERROR: previous MSI not found: "%OLD_MSI%"
  exit /b 2
)

REM ---- Environment checks ----------------------------------------------------
REM Why: the package is per-user. If this script ran elevated, the installation would
REM go into the profile of the administrator account, not into the profile of the user
REM who starts efa. The test would then validate the wrong location.
net session >nul 2>&1
if not errorlevel 1 (
  echo ERROR: run this script as the normal user, not from an elevated ^(Administrator^) prompt.
  exit /b 2
)

REM Why: msival2 and its ICE rule file are needed for step 1. Searching them now prevents
REM a run where the package would be installed without having been validated.
REM Why the search: the SDK version folder differs between installations.
set "MSIVAL2="
set "DARICE="
for /f "delims=" %%F in ('dir /b /s "%ProgramFiles(x86)%\Windows Kits\10\bin\msival2.exe" 2^>nul') do if not defined MSIVAL2 set "MSIVAL2=%%F"
for /f "delims=" %%F in ('dir /b /s "%ProgramFiles(x86)%\Windows Kits\10\bin\darice.cub" 2^>nul') do if not defined DARICE set "DARICE=%%F"
if not defined MSIVAL2 (
  echo ERROR: msival2.exe not found. Install the Windows SDK ^(see windowsmsiinstaller-msitools.md, section 5.2^).
  exit /b 2
)
if not defined DARICE (
  echo ERROR: darice.cub not found. Install the Windows SDK ^(see windowsmsiinstaller-msitools.md, section 5.2^).
  exit /b 2
)

REM Why a timestamp: each run keeps its own logs, so results can be compared later.
for /f %%T in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd-HHmmss"') do set "STAMP=%%T"
set "LOG_DIR=%TEMP%\efa-msi-validation\%STAMP%"
mkdir "%LOG_DIR%" 2>nul
if not exist "%LOG_DIR%\" (
  echo ERROR: cannot create log directory "%LOG_DIR%"
  exit /b 2
)

set "FAILED=0"
set "INSTALLED=0"
set "LAST_MSI="

REM ---- 1. ICE validation -----------------------------------------------------
echo [1/4] ICE validation: "%NEW_MSI%"
REM Why first: a package that fails ICE must never be installed on the test machine.
REM Why darice.cub: it is the ICE rule set of the Windows Installer SDK, the same rules
REM that "wix msi validate" applies in the WiX variant.
"%MSIVAL2%" "%NEW_MSI%" "%DARICE%" > "%LOG_DIR%\ice.log" 2>&1
if errorlevel 1 (
  echo FAIL: ICE validation reported errors. See "%LOG_DIR%\ice.log"
  set "FAILED=1"
  goto CLEANUP
)
echo PASS: ICE validation

REM ---- 2. Installation -------------------------------------------------------
echo [2/4] Installation
if defined OLD_MSI goto INSTALL_OLD
goto INSTALL_NEW

:INSTALL_OLD
echo   Installing previous version (start of upgrade test) ...
call :MSI_INSTALL "%OLD_MSI%" install-old
if errorlevel 1 (
  echo FAIL: previous version could not be installed. See "%LOG_DIR%\install-old.log"
  set "FAILED=1"
  goto CLEANUP
)
set "INSTALLED=1"
set "LAST_MSI=%OLD_MSI%"

:INSTALL_NEW
echo   Installing new version ...
call :MSI_INSTALL "%NEW_MSI%" install-new
if errorlevel 1 (
  echo FAIL: new version could not be installed. See "%LOG_DIR%\install-new.log"
  set "FAILED=1"
  goto CLEANUP
)
set "INSTALLED=1"
set "LAST_MSI=%NEW_MSI%"
echo PASS: installation

REM ---- 3. Verification of installed content ----------------------------------
REM Why: msiexec can return success even if files or shortcuts are missing,
REM e.g. due to a wrong component setup. Both are checked explicitly.
echo [3/4] Verifying installed files and shortcuts
call :CHECK_FILES
if errorlevel 1 set "FAILED=1"
call :CHECK_SHORTCUTS
if errorlevel 1 set "FAILED=1"

REM ---- 4. Uninstallation and removal check -----------------------------------
echo [4/4] Uninstallation and removal check
call :MSI_UNINSTALL "%LAST_MSI%" uninstall
if errorlevel 1 (
  echo FAIL: uninstallation failed. See "%LOG_DIR%\uninstall.log"
  set "FAILED=1"
  goto CLEANUP
)
set "INSTALLED=0"
call :CHECK_REMOVED
if errorlevel 1 set "FAILED=1"
goto END

REM ---- Cleanup after a failed step -------------------------------------------
:CLEANUP
REM Why: a failed test must not leave a half-tested product on the machine.
if "%INSTALLED%"=="1" (
  echo Cleaning up: removing test installation ...
  call :MSI_UNINSTALL "%LAST_MSI%" cleanup-uninstall
)
goto END

REM ---- Usage -----------------------------------------------------------------
:USAGE
echo Usage: validatemsi-msitools.bat ^<new.msi^> [old.msi ^| -] [installdir]
exit /b 2

REM ---- Result ----------------------------------------------------------------
:END
echo.
if "%FAILED%"=="0" (
  echo RESULT: all checks PASSED. Logs: "%LOG_DIR%"
  exit /b 0
)
echo RESULT: at least one check FAILED. Logs: "%LOG_DIR%"
exit /b 1

REM ============================================================================
REM Subroutines. They are placed after :END, which always exits, so they are
REM only reached through "call".
REM ============================================================================

:MSI_INSTALL
REM %~1 = MSI file, %~2 = log file tag
REM Why /qn: silent and reproducible. Why /l*v: verbose log for diagnosing failures.
REM Why INSTALLDIR: the directory property of the msitools package (Directory Id="INSTALLDIR").
REM Why 3010 is accepted: it means success with a pending reboot, not a failed install.
msiexec /i "%~1" /qn /norestart INSTALLDIR="%INSTALL_DIR%" /l*v "%LOG_DIR%\%~2.log"
set "RC=%ERRORLEVEL%"
if "%RC%"=="0" exit /b 0
if "%RC%"=="3010" exit /b 0
echo   msiexec install returned %RC%
exit /b 1

:MSI_UNINSTALL
REM %~1 = MSI file of the installed product, %~2 = log file tag
REM Why the MSI file: msiexec /x locates the product by its ProductCode, which is
REM taken from the package that was installed last.
msiexec /x "%~1" /qn /norestart /l*v "%LOG_DIR%\%~2.log"
set "RC=%ERRORLEVEL%"
if "%RC%"=="0" exit /b 0
if "%RC%"=="3010" exit /b 0
echo   msiexec uninstall returned %RC%
exit /b 1

:CHECK_FILES
REM Why: verifies the program files that efa needs to start.
set "MISSING=0"
for %%F in (%REQUIRED_FILES%) do (
  if not exist "%INSTALL_DIR%\%%F" (
    echo   MISSING file: %%F
    set "MISSING=1"
  )
)
if "%MISSING%"=="1" (
  echo FAIL: required files missing in "%INSTALL_DIR%"
  exit /b 1
)
echo PASS: required files present
exit /b 0

:FIND_SHORTCUTS
REM Sets SC_BASE and SC_BTHS to 1 if a matching .lnk exists in the user's Desktop
REM or Start Menu (Programs) folder.
REM Why PowerShell: the Desktop can be redirected (e.g. to OneDrive), so
REM %USERPROFILE%\Desktop is not reliable. GetFolderPath returns the real location.
set "DESKTOP_DIR="
set "PROGRAMS_DIR="
for /f "delims=" %%P in ('powershell -NoProfile -Command "[Environment]::GetFolderPath([Environment+SpecialFolder]::Desktop)"') do set "DESKTOP_DIR=%%P"
for /f "delims=" %%P in ('powershell -NoProfile -Command "[Environment]::GetFolderPath([Environment+SpecialFolder]::Programs)"') do set "PROGRAMS_DIR=%%P"
set "SC_BASE=0"
set "SC_BTHS=0"
for %%L in ("%DESKTOP_DIR%" "%PROGRAMS_DIR%") do (
  REM Why the guard: "dir /s" with an empty path would search the root of the drive.
  if not "%%~L"=="" for /f "delims=" %%S in ('dir /b /s "%%~L\*.lnk" 2^>nul') do (
    REM Why exact comparison: a substring match would also accept unrelated shortcuts.
    if /i "%%~nxS"=="%SHORTCUT_BASE%" set "SC_BASE=1"
    if /i "%%~nxS"=="%SHORTCUT_BTHS%" set "SC_BTHS=1"
  )
)
exit /b 0

:CHECK_SHORTCUTS
call :FIND_SHORTCUTS
if "%SC_BASE%"=="0" echo   MISSING shortcut %SHORTCUT_BASE%
if "%SC_BTHS%"=="0" echo   MISSING shortcut %SHORTCUT_BTHS%
if "%SC_BASE%"=="0" exit /b 1
if "%SC_BTHS%"=="0" exit /b 1
echo PASS: shortcuts present
exit /b 0

:CHECK_REMOVED
REM Why: uninstall must remove the program files and the shortcuts. Runtime data
REM created by efa is not checked, because an uninstaller must not delete user data.
set "LEFT=0"
if exist "%INSTALL_DIR%\program\efa.jar" (
  echo   LEFT behind: program\efa.jar
  set "LEFT=1"
)
if exist "%INSTALL_DIR%\runefa.bat" (
  echo   LEFT behind: runefa.bat
  set "LEFT=1"
)
call :FIND_SHORTCUTS
if "%SC_BASE%"=="1" (
  echo   LEFT behind: shortcut %SHORTCUT_BASE%
  set "LEFT=1"
)
if "%SC_BTHS%"=="1" (
  echo   LEFT behind: shortcut %SHORTCUT_BTHS%
  set "LEFT=1"
)
if "%LEFT%"=="1" (
  echo FAIL: uninstall left files or shortcuts behind
  exit /b 1
)
echo PASS: uninstall removed program files and shortcuts
exit /b 0
