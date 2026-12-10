# 설치 화면 미리보기 (CI 전용): Setup.exe 를 실제로 띄워 화면을 찍고, 사진을 작업 알림(annotation)으로 남긴다.
# (main 이 아닌 브랜치에서 수동 실행할 때만. 아티팩트를 받을 수 없는 환경에서도 알림 API 로 사진을 읽을 수 있게)
param([string]$Setup)
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System; using System.Runtime.InteropServices;
public class W {
  [DllImport("user32.dll")] public static extern IntPtr FindWindow(string c, string t);
  [DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool ClientToScreen(IntPtr h, ref POINT p);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
  [DllImport("user32.dll")] public static extern void mouse_event(int f, int x, int y, int d, int e);
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L, T, R, B; }
  [StructLayout(LayoutKind.Sequential)] public struct POINT { public int X, Y; }
}
"@
$script:cnt = 0
# 예전 Readystart Hub(PyInstaller 앱)에서 설치 파일을 실행한 상황을 흉내 낸다: 지워진 임시 폴더 정보가 넘어온 상태
$inst = Join-Path $env:LOCALAPPDATA "Programs\Readystart Hub\ReadystartHub.exe"
$env:_PYI_APPLICATION_HOME_DIR = Join-Path $env:TEMP "_MEI999999"
$env:_PYI_ARCHIVE_FILE = $inst
$env:_PYI_PARENT_PROCESS_LEVEL = "1"
$proc = Start-Process $Setup -PassThru
$h = [IntPtr]::Zero
for ($i = 0; $i -lt 120 -and $h -eq [IntPtr]::Zero; $i++) {
  Start-Sleep -Milliseconds 500
  $h = [W]::FindWindow("TWizardForm", $null)
  if ($h -eq [IntPtr]::Zero) {   # Inno 버전에 따라 창 이름이 달라서, 설치 프로세스(.tmp)의 주 창도 찾아본다
    $t = Get-Process | Where-Object { $_.ProcessName -like "*Setup*" -and $_.MainWindowHandle -ne 0 } | Select-Object -First 1
    if ($t) { $h = $t.MainWindowHandle }
  }
}
if ($h -eq [IntPtr]::Zero) {
  $ps = (Get-Process | Where-Object { $_.MainWindowHandle -ne 0 } | ForEach-Object { "$($_.ProcessName)=$($_.MainWindowTitle)" }) -join "; "
  Write-Host "::warning::설치 창을 찾지 못함: $ps"
  exit 0
}
Write-Host "설치 창: $h"
Start-Sleep -Seconds 2
[W]::SetForegroundWindow($h) | Out-Null

function Geo {
  $r = New-Object W+RECT; [W]::GetClientRect($h, [ref]$r) | Out-Null
  $p = New-Object W+POINT; [W]::ClientToScreen($h, [ref]$p) | Out-Null
  return @($p.X, $p.Y, $r.R, $r.B)
}
function Shot([string]$name) {
  $g = Geo
  $bmp = New-Object System.Drawing.Bitmap $g[2], $g[3]
  $gr = [System.Drawing.Graphics]::FromImage($bmp)
  $gr.CopyFromScreen($g[0], $g[1], 0, 0, $bmp.Size)
  $sc = 600.0 / $g[2]
  $small = New-Object System.Drawing.Bitmap $bmp, ([int]($g[2] * $sc)), ([int]($g[3] * $sc))
  $enc = [System.Drawing.Imaging.ImageCodecInfo]::GetImageEncoders() | Where-Object { $_.MimeType -eq "image/jpeg" }
  $ep = New-Object System.Drawing.Imaging.EncoderParameters 1
  $ep.Param[0] = New-Object System.Drawing.Imaging.EncoderParameter ([System.Drawing.Imaging.Encoder]::Quality), 55L
  $ms = New-Object System.IO.MemoryStream
  $small.Save($ms, $enc, $ep)
  $b64 = [Convert]::ToBase64String($ms.ToArray())
  # 알림 한 개는 4096 자까지, 한 단계에 종류별 10 개까지 → 4000 자씩 나눠 notice/warning/error 를 돌려 쓴다
  $n = [Math]::Ceiling($b64.Length / 4000)
  for ($k = 0; $k -lt $n; $k++) {
    $part = $b64.Substring($k * 4000, [Math]::Min(4000, $b64.Length - $k * 4000))
    $kind = @("notice", "warning", "error")[$script:cnt % 3]
    $script:cnt++
    Write-Host "::$kind title=shot $name $($k + 1)/$n::$part"
  }
  Write-Host "찍음: $name ($($g[2])x$($g[3]))"
}
function Click([double]$x, [double]$y) {
  $g = Geo; $s = $g[2] / 960.0
  [W]::SetCursorPos([int]($g[0] + $x * $s), [int]($g[1] + $y * $s)) | Out-Null
  Start-Sleep -Milliseconds 150
  [W]::mouse_event(2, 0, 0, 0, 0); [W]::mouse_event(4, 0, 0, 0, 0)
  Start-Sleep -Milliseconds 700
}
Shot "1_start"
Click 885 35
Shot "2_help"
Click 885 35
Click 802 479
Start-Sleep -Milliseconds 300
Shot "3_progress"
for ($i = 0; $i -lt 40; $i++) { Start-Sleep -Milliseconds 500 }
Shot "4_done"
Click 802 479
Start-Sleep -Seconds 12
$hub = Get-Process -Name ReadystartHub -ErrorAction SilentlyContinue
$wins = (Get-Process | Where-Object { $_.MainWindowHandle -ne 0 } | ForEach-Object { "$($_.ProcessName)=$($_.MainWindowTitle)" }) -join "; "
Write-Host "::notice title=after finish::ReadystartHub 프로세스 $(@($hub).Count)개 / 창: $wins"
$h = [IntPtr]::Zero
$t = Get-Process | Where-Object { $_.MainWindowHandle -ne 0 -and ($_.ProcessName -like "ReadystartHub*") } | Select-Object -First 1
if ($t) { $h = $t.MainWindowHandle; Shot "5_after_finish" }
Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
Get-Process | Where-Object { $_.ProcessName -like "*.tmp" -or $_.ProcessName -like "ReadystartHub*" } | Stop-Process -Force -ErrorAction SilentlyContinue
