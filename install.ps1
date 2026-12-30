$ErrorActionPreference = "Stop"
$app = "$env:LOCALAPPDATA\FlashSubs"
$vlc = "$env:APPDATA\vlc"
if (Get-Process vlc -ErrorAction SilentlyContinue) { throw "Close VLC, then run again." }
New-Item -ItemType Directory -Force $app, "$vlc\lua\intf", "$vlc\flashsubs" | Out-Null
Copy-Item "$PSScriptRoot\helper.py" $app -Force
Copy-Item "$PSScriptRoot\flashsubs.lua" "$vlc\lua\intf" -Force

python -m venv "$app\venv"
if ($LASTEXITCODE) { throw "Python 3 not found." }
& "$app\venv\Scripts\python.exe" -m pip install faster-whisper
if ($LASTEXITCODE) { throw "Package install failed." }
& "$app\venv\Scripts\python.exe" "$app\helper.py" --setup
if ($LASTEXITCODE) { throw "Model download failed." }

$rc = "$vlc\vlcrc"
$lines = @(); if (Test-Path $rc) { $lines = @(Get-Content $rc -Encoding UTF8); Copy-Item $rc "$rc.flashsubs-backup" -Force }
if ($lines -match '^(extraintf|lua-intf)=(?!luaintf$|flashsubs$).+') {
  throw "VLC already uses an extra interface. Not changing it."
}
$lines = @($lines | Where-Object { $_ -notmatch '^#?(extraintf|lua-intf)=' }) + "extraintf=luaintf" + "lua-intf=flashsubs"
[IO.File]::WriteAllLines($rc, [string[]]$lines)

$link = (New-Object -ComObject WScript.Shell).CreateShortcut("$([Environment]::GetFolderPath('Startup'))\FlashSubs.lnk")
$link.TargetPath = "$app\venv\Scripts\pythonw.exe"
$link.Arguments = "`"$app\helper.py`""
$link.Save()
Start-Process $link.TargetPath $link.Arguments
Write-Host "Done. Open an English video in VLC."
