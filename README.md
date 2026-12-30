# FlashSubs
Automatic English subtitles in VLC 3 on Windows. Offline after install, CPU only.

**Status: first build, not yet tested on a real PC.**

## Install
1. Install VLC 3 and Python 3 (tick "Add python.exe to PATH").
2. Close VLC and double-click `install.bat` (needs internet once).
3. Open a video in VLC.

Videos that already have subtitles are left alone. A finished transcript is saved as `.srt` beside the video.

## Uninstall
`powershell -ExecutionPolicy Bypass -File uninstall.ps1`

## Problems
See `%LOCALAPPDATA%\FlashSubs\helper.log`. In VLC, Tools > Messages (verbosity 2) shows script errors.

## Not done yet
Single .exe installer, tray on/off, GPU (Vulkan), other players, FTP/HTTP links.
