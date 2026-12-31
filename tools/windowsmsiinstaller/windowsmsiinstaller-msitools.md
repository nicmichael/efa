# efa Windows MSI Installer (msitools variant) – Build and Validation Guide

## 0. Introduction

Former versions of efa used *GkSetup(FREE Edition) V2.31* which is no longer available for download, and is not likely to support newer versions of windows.

So since efa 2.4.0, no windows installer was available for Windows. Nonetheless, the download statistics of the windows installer for efa 2.4.0 were much higher than the zip files for manual installation.

So a new Windows installer was needed. 

Several design decisions were imminent

- installer needs to be built under Linux...

  - so that it can be included in the standard build script

  - so that delivering a virus through the installer by building on a potentially infected windows machine is avoided.

- also, the installer should not need have special dependencies, so that a build machine is easy to set up. 

So we stuck with the msitools on linux which CAN create an msi installer, but only supports a minimum set of features.

## 1. Overview

| Part                              | Runs on                | Purpose                                                                                 |
| --------------------------------- | ---------------------- | --------------------------------------------------------------------------------------- |
| `windowsmsiinstaller-msitools.sh` | Linux (build host)     | Creates the `.msi` package with msitools (`wixl`). Called from `makeDist.sh`.           |
| `validatemsi-msitools.bat`        | Windows (test machine) | ICE validation (msival2), silent install, upgrade, file and shortcut checks, uninstall. |

## 2. Differences to the WiX 5 variant

| Topic          | msitools variant                                                                  |
| -------------- | --------------------------------------------------------------------------------- |
| Build tool     | msitools `wixl` (distribution package)                                            |
| Schema         | WiX 3 (`.../wix/2006/wi`)                                                         |
| Wizard         | **No wizard**                                                                     |
| Install folder | Default `%LOCALAPPDATA%\efa`, other folder only with `msiexec ... INSTALLDIR=...` |
| JDK link       | `efa-JDK-Download.url` in the Start Menu folder `efa`                             |
| ICE validation | `msival2.exe` with `darice.cub` from the Windows SDK                              |
| Scope          | Per-user (`InstallScope="perUser"`)                                               |

## 3. Installer behaviour

### 3.0 Basics

From GitHub, the user downloads a zip file "efa$VERSION-msiinstaller.zip" which contains installation instructions in German and English as well as the actual MSI installer file

### 3.1 Installation

- No wizard. A double-click on the MSI file starts the default Windows Installer dialog. The package installs into `%LOCALAPPDATA%\efa` for the current user. No administrator rights are needed.
  Also, there is very little user interaction; just for the time of the installation, a small popup windows appears which informs about the installation progress. 
- No final success Message is displayed.
- Installed content: all files of the distribution tree, except Linux `*.sh` files.
- Start Menu folder `efa` with `efaBths`, `efaBase` and `efa-JDK-Download.url`.
- Desktop shortcuts `efaBths` and `efaBase`.
- Both launchers start with the install folder as working directory, because `runefa.bat`
  uses relative paths (`program/efa.jar`).

### 3.2 JDK

The installer does not ship or detect a JDK. The `.url` shortcut opens a local file with instructions where to get a free OpenJDK package with an MSI Installer. 

**Documented limitation:** `runefa.bat` starts efa with `java` and `javaw` taken from `PATH`,
not from `JAVA_HOME`. A JDK that is installed but not in `PATH` does not start efa.

## 4. Linux build host

### 4.1 Requirements

| Requirement                               | Why                                                             |
| ----------------------------------------- | --------------------------------------------------------------- |
| msitools (`wixl`)                         | Builds the MSI.                                                 |
| `zip`                                     | Creates the installation ZIP.                                   |
| `html2text`                               | Creates the text version of the Java download page for the ZIP. |
| `bash`, `sed`, `find`, `cp`, `sort` (GNU) | Used by the script.                                             |
| `osslsigncode`                            | Only when code signing is enabled (section 6).                  |

### 4.2 Installation (Debian/Ubuntu)

```bash
# 1. msitools (provides wixl)
sudo apt install msitools

# 2. Check
wixl --version
```

For other distributions install the package `msitools` with the package manager
(for example `dnf install msitools` or `pacman -S msitools`).

### 4.3 Build

The build runs automatically inside `makeDist.sh` after the archives are created:

```bash
bash ${EFASRC}/tools/windowsmsiinstaller-msitools.sh ${MAKEDIST} ${DIST}/efa${MSI_NAME}.msi ${VERSION}
```

`MSI_NAME` is `VERSION` with `#` replaced by `_` (for example `2.4.1#19` gives `efa2.4.1_19.msi`, because a `#` in the file name is awkward in Windows command lines).

Manual run:

```bash
bash src/tools/windowsmsiinstaller-msitools.sh /path/to/makedist /path/to/dist/efa2.4.1.msi 2.4.1
```

Steps performed by the script:

1. Copies the distribution tree to a temporary staging directory.
2. Removes Linux `*.sh`, `*.tmp` and `*.bak` files from the staging copy.
3. Converts all `*.bat` files in the staging copy to CRLF.
4. Generates the nested directory tree and one component per file (`Guid="*"`).
5. Writes the `.url` file for the JDK link.
6. Builds the MSI with `wixl -v -a x64`.
7. Creates `efa<version>-msi.zip` next to the MSI. The `#` of beta versions is replaced by `_`.
   The ZIP contains: the MSI, `LICENSE` (from `src/LICENSE`), `COPYING.TXT`, `README_DE.txt`,
   `README_EN.txt` and `efa-Java-Download.txt` (text version of the Java page, made with `html2text`).
8. Removes the temporary directory (also on error).

Errors stop the build with exit code 1 (build) or 2 (usage or missing input).
`makeDist.sh` stops at the first error.

## 5. Windows test machine

### 5.1 Requirements

| Requirement                                           | Why                                                                                    |
| ----------------------------------------------------- | -------------------------------------------------------------------------------------- |
| Windows 10 or 11 (64 bit)                             | Windows Installer is built in.                                                         |
| Normal user account (**not** elevated)                | The package is per-user. An elevated run would install into the administrator profile. |
| Windows SDK (provides `msival2.exe` and `darice.cub`) | ICE validation.                                                                        |
| JDK 8 or newer                                        | Only for the functional start test of efa.                                             |

### 5.2 Installation of the Windows SDK (normal user)

The Windows SDK is installed through the Visual Studio Installer or as a standalone package.
Find the current package name with:

```powershell
winget search "Windows SDK"
```

Then install the package shown, for example:

```powershell
winget install <package-id-from-search>
```

Check that the tools exist (the version folder differs):

```powershell
dir /b /s "%ProgramFiles(x86)%\Windows Kits\10\bin\msival2.exe"
dir /b /s "%ProgramFiles(x86)%\Windows Kits\10\bin\darice.cub"
```

## 6. Code signing (prepared, disabled)

This step is prepared, but currently disabled/commented out. 

The signing step is at the end of `windowsmsiinstaller-msitools.sh`, inside a commented block marked "CODE SIGNING". An unsigned MSI works, but Windows SmartScreen warns on download and first run.

To enable it once a certificate exists:

1. Install `osslsigncode` on the Linux build host (commands below).
2. Store the `.pfx` file outside the repository.
3. Store the password in a file that only the build user can read.
4. Remove the leading `# ` from the block and set `SIGN_PFX` and `SIGN_PASSFILE`.
5. Replace the placeholders `<project URL>` and `<RFC 3161 timestamp server URL>`.

Install on Debian/Ubuntu (other distributions: `dnf install osslsigncode` or `pacman -S osslsigncode`):

```bash
sudo apt install osslsigncode

# Check
osslsigncode --version
```

## 7. Validation on Windows

### 7.1 Usage

Run from a normal (not elevated) command prompt.

```bat
REM New package only: ICE validation, install, verification, uninstall
validatemsi-msitools.bat efa2.4.1.msi

REM Upgrade test: install the previous release first, then upgrade to the new one
validatemsi-msitools.bat efa2.4.1.msi efa2.4.0.msi

REM Custom install folder, no upgrade test ("-" as placeholder)
validatemsi-msitools.bat efa2.4.1.msi - "D:\efa"
```

| Argument         | Required | Meaning                                              |
| ---------------- | -------- | ---------------------------------------------------- |
| `new.msi`        | yes      | Package to validate.                                 |
| `old.msi` or `-` | no       | Previous release for the upgrade test. `-` skips it. |
| `installdir`     | no       | Install folder. Default: `%LOCALAPPDATA%\efa`.       |

### 7.2 What the script checks

| Step | Check                                                                                                                          | Failure means                                                                  |
| ---- | ------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------ |
| 1    | `msival2.exe` with `darice.cub` (ICE rules)                                                                                    | The package violates Windows Installer consistency rules. It is not installed. |
| 2    | Silent install (`msiexec /i ... /qn INSTALLDIR=...`), optionally old version then upgrade                                      | Installation or upgrade path is broken.                                        |
| 3a   | Required files exist (`program\efa.jar`, `program\efahelp.jar`, `program\efa.sec`, `runefa.bat`, `efaBase.bat`, `efaBths.bat`) | Package content is incomplete.                                                 |
| 3b   | Shortcuts named exactly `efaBase.lnk` and `efaBths.lnk` exist in the current user's Desktop and Start Menu                     | Shortcuts were not created.                                                    |
| 4    | Silent uninstall and check that program files and shortcuts are gone                                                           | Uninstall leaves files or shortcuts behind.                                    |

Exit codes:

| Code | Meaning                                                                                                 |
| ---- | ------------------------------------------------------------------------------------------------------- |
| 0    | All checks passed.                                                                                      |
| 1    | At least one check failed. A test installation is removed automatically.                                |
| 2    | Usage or environment error (for example elevated prompt or missing Windows SDK). Nothing was installed. |

### 7.3 Logs

Each run writes logs to `%TEMP%\efa-msi-validation\<timestamp>\`: `ice.log`, `install-old.log`,
`install-new.log`, `uninstall.log`, `cleanup-uninstall.log`.

### 7.4 Manual checks still required

1. Start efa from the Desktop and from the Start Menu.
2. Open the `efa-JDK-Download.url` entry and check that it opens the download page.
3. Check that the install folder is writable for the user (save a test entry in efa).

 

## 8. Known limitations and open decisions

- **No install wizard.** `wixl` cannot build the WixUI dialogs. The license page, the folder
  choice and the JDK page of the WiX variant are not available in this variant.
  The folder choice (option C) can only be set with `msiexec ... INSTALLDIR=...`.
- **No license acceptance dialog.** `COPYING.TXT` is not shown during installation.
- **ICE validation is Windows-only.** It cannot run on the Linux host.
- **No automatic JDK detection.** The JDK link is a Start Menu entry only.
- **Shortcut detection uses exact file names.** `efaBths.lnk` and `efaBase.lnk` must match the
  `SHORTCUT_BASE` and `SHORTCUT_BTHS` values in `validatemsi-msitools.bat` and the `Shortcut`
  names in `windowsmsiinstaller-msitools.sh`.
- **Runtime data is kept on uninstall.** Files that efa creates while running are not removed.
- **MSI version drops beta suffixes.** `2.4.1#19` and `2.4.1` produce the same ProductVersion `2.4.1`. Use a new base version for each release that must be installed over another one.
- **Line endings.** `validatemsi-msitools.bat` must keep CRLF. The Linux script is run with `bash`.
- **Code signing is not enabled** (section 6).
