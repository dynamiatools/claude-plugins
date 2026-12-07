# Saves the image in the Windows clipboard to a PNG. Run through powershell.exe from WSL.
#   -Out <png>
# Exit codes: 0 ok, 2 no image in the clipboard.
param([Parameter(Mandatory)][string]$Out)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$img = [System.Windows.Forms.Clipboard]::GetImage()
if (-not $img) { Write-Output 'no image in the clipboard'; exit 2 }
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Out) | Out-Null
$img.Save($Out, [System.Drawing.Imaging.ImageFormat]::Png); $w = $img.Width; $h = $img.Height; $img.Dispose()
Write-Output "saved $Out ($w x $h)"
