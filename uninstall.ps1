$vlc = "$env:APPDATA\vlc"
if (Get-Process vlc -ErrorAction SilentlyContinue) { throw "Close VLC, then run again." }
Get-CimInstance Win32_Process -Filter "Name like 'python%'" | Where-Object CommandLine -like "*FlashSubs*helper.py*" |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
$rc = "$vlc\vlcrc"
if (Test-Path $rc) {
  $lines = @(Get-Content $rc -Encoding UTF8 | Where-Object { $_ -notmatch '^(extraintf=luaintf|lua-intf=flashsubs)$' })
  [IO.File]::WriteAllLines($rc, [string[]]$lines)
}
Remove-Item "$([Environment]::GetFolderPath('Startup'))\FlashSubs.lnk", "$vlc\lua\intf\flashsubs.lua" -ErrorAction SilentlyContinue
Start-Sleep 1
Remove-Item "$vlc\flashsubs", "$env:LOCALAPPDATA\FlashSubs" -Recurse -Force -ErrorAction SilentlyContinue
Write-Host "FlashSubs removed."
