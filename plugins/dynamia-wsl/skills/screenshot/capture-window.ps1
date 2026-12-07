# Captures one Windows window to a PNG. Run through powershell.exe from WSL.
#   -List                     print the titles of windows that have one (only when the user asked)
#   -Title <text> -Out <png>  capture the single window whose title contains <text>
# Exit codes: 0 ok, 2 no match, 3 more than one match, 4 minimized, 5 capture failed.
param([string]$Title, [string]$Out, [switch]$List)
$ErrorActionPreference = 'Stop'
$wins = @(Get-Process | Where-Object { $_.MainWindowHandle -ne 0 -and $_.MainWindowTitle })
if ($List) { $wins | ForEach-Object { '{0}`t{1}' -f $_.ProcessName, $_.MainWindowTitle }; exit 0 }
if (-not $Title -or -not $Out) { Write-Error 'need -Title and -Out'; exit 1 }
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System; using System.Runtime.InteropServices;
public class CW {
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L, T, R, B; }
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr dc, uint flags);
  [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
}
"@
[void][CW]::SetProcessDPIAware()
$m = @($wins | Where-Object { $_.MainWindowTitle -like "*$Title*" })
if ($m.Count -eq 0) { Write-Output "no window matches '$Title'"; exit 2 }
if ($m.Count -gt 1) { Write-Output "$($m.Count) windows match '$Title': be more specific"; exit 3 }
$h = $m[0].MainWindowHandle
if ([CW]::IsIconic($h)) { Write-Output 'window is minimized: restore it first'; exit 4 }
$r = New-Object CW+RECT
[void][CW]::GetWindowRect($h, [ref]$r)
$w = $r.R - $r.L; $ht = $r.B - $r.T
if ($w -le 0 -or $ht -le 0) { Write-Output 'empty window'; exit 5 }
$bmp = New-Object System.Drawing.Bitmap $w, $ht
$g = [System.Drawing.Graphics]::FromImage($bmp)
$dc = $g.GetHdc()
$ok = [CW]::PrintWindow($h, $dc, 2)   # 2 = PW_RENDERFULLCONTENT
$g.ReleaseHdc($dc); $g.Dispose()
if (-not $ok) { Write-Output 'PrintWindow failed'; exit 5 }
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Out) | Out-Null
$bmp.Save($Out, [System.Drawing.Imaging.ImageFormat]::Png); $bmp.Dispose()
Write-Output "saved $Out ($w x $ht)"
