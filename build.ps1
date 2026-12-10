# ASCII Wallpaper -> tek dosya .exe derler.  Calistirma:  powershell -ExecutionPolicy Bypass -File build.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

python -m pip install --quiet pyinstaller pygame numpy pillow pyaudiowpatch
python make_icon.py

python -m PyInstaller --noconfirm --clean --onefile --windowed `
    --name ASCIIWallpaper `
    --icon icon.ico `
    --add-data "icon.ico;." `
    --hidden-import cat_scene `
    --hidden-import pyaudiowpatch `
    --exclude-module matplotlib --exclude-module scipy --exclude-module pandas `
    app.py

Write-Host ""
Write-Host "Hazir: $PSScriptRoot\dist\ASCIIWallpaper.exe"
