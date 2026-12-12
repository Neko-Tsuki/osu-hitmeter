# 在 Windows 上构建 -> dist\osu-hitmeter.exe
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

Write-Host "==> 安装依赖"
py -m pip install -r requirements.txt "pyinstaller>=6" | Out-Null

Write-Host "==> 构建"
py -m PyInstaller packaging/osu-hitmeter.spec --noconfirm --clean --distpath dist --workpath build

Write-Host ""
Write-Host "完成: dist\osu-hitmeter.exe"
Get-ChildItem dist
