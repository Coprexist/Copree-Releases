# Copree Launcher Installer

## Main Repository

[Copree](https://github.com/Coprexist/Copree) - AI Chat Framework

## Download

Go to [Releases](https://github.com/Coprexist/Copree-Releases/releases) to download the latest version.

## Installation

1. Download `Copree-Installer.exe`
2. Run the installer
3. Select installation language (English / Simplified Chinese)
4. Choose installation directory (default: `%LOCALAPPDATA%\Copree`)
5. Complete installation

## Uninstall

- Start Menu -> Copree -> Uninstall Copree
- Or Control Panel -> Programs and Features -> Copree Launcher -> Uninstall

## Release Pipeline

Windows / macOS / Linux builds are produced by `.github/workflows/build.yml`, which reads the
product name, asset names and icons from the main repository's `branding.json` — no brand
strings live in this repository.

A tag pushed to the main repository (`v*`) is the single source of truth. The workflow runs
in three ways, all converging on one `detect` job:

- `repository_dispatch` with the tag in the payload (the normal path);
- manual `workflow_dispatch` with a tag input (verification / re-run);
- a 15-minute schedule that reads the newest `v*` tag from the main repository and builds it
  only if this repository has no release for it yet.

The scheduled path exists because a dispatch token can expire silently: the tag is pushed, the
build is never requested, and nothing reports an error.

The launcher spec, GUI source and packaging scripts are maintained in this repository;
`scripts/stage.sh` copies them over the main repository checkout before packaging. The bundled
Python runtime is copied into the built application after PyInstaller by
`scripts/inject_runtime.py`, then `scripts/check_bundle.py` initializes Tcl from the packaged
`_tkinter` and `_tcl_data` to verify their versions match. `gui-requirements.txt` pins the
launcher dependency set; a change there requires rebuilding all three platforms.

## Changelog

### v0.4.0 (2026-08-24)

**New Features**

- Desktop EXE installer for Windows
- GUI launcher with CustomTkinter
- Auto-start on boot
- Minimize to system tray
- Port configuration
- Log panel with brief/detailed modes

**Improvements**

- Fixed Windows window icon issue
- Increased font size for better readability
- Scrollable settings page
- Single window view switching

**Technical Details**

- Built with NSIS 3.09
- UTF-8 Chinese character support
- Installer size: ~40MB
- License: MIT License

## License

MIT License
