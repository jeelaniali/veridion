# Download the ONNX models Veridion needs into backend\models\ (they are gitignored).
# Run from the repo root in PowerShell:
#   powershell -ExecutionPolicy Bypass -File deploy\fetch_models.ps1
#   ... -Force       re-download even if present
#   ... -NoVerify    skip sha256 check (if upstream re-published a file)
param([switch]$Force, [switch]$NoVerify)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'   # Invoke-WebRequest is very slow with the progress bar on PS 5.1
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$Root = Split-Path -Parent $PSScriptRoot
$Dest = Join-Path $Root 'backend\models'
New-Item -ItemType Directory -Force -Path $Dest | Out-Null

$models = @(
  @{ Name = 'face_detection_yunet_2023mar.onnx'
     Url  = 'https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx'
     Sha  = '8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4' },
  @{ Name = 'face_recognition_sface_2021dec.onnx'
     Url  = 'https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx'
     Sha  = '0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79' },
  @{ Name = 'minifasnet_v2.onnx'
     Url  = 'https://huggingface.co/garciafido/minifasnet-v2-anti-spoofing-onnx/resolve/main/minifasnet_v2.onnx'
     Sha  = 'd7b3cd9ba8a7ceb13baa8c4720902e27ca3112eff52f926c08804af6b6eecc7b' }
)

$fail = $false
foreach ($m in $models) {
  $out = Join-Path $Dest $m.Name
  if ((Test-Path $out) -and ((Get-Item $out).Length -gt 0) -and -not $Force) {
    Write-Host "ok       $($m.Name) (already present)"
  } else {
    Write-Host "download $($m.Name)"
    try {
      Invoke-WebRequest -Uri $m.Url -OutFile "$out.part" -UseBasicParsing
      Move-Item -Force "$out.part" $out
    } catch {
      Write-Host "ERROR: download failed: $($m.Url) -- $($_.Exception.Message)" -ForegroundColor Red
      Remove-Item -ErrorAction SilentlyContinue "$out.part"
      $fail = $true; continue
    }
  }
  if (-not $NoVerify) {
    $got = (Get-FileHash -Algorithm SHA256 $out).Hash.ToLower()
    if ($got -ne $m.Sha) {
      Write-Host "ERROR: checksum mismatch for $($m.Name)`n  expected $($m.Sha)`n  got      $got`n  Delete it and retry, or use -NoVerify." -ForegroundColor Red
      $fail = $true
    }
  }
}

if (Test-Path (Join-Path $Dest 'sidtd_field_forgery.json')) {
  Write-Host "ok       sidtd_field_forgery.json (optional, present)"
} else {
  Write-Host "note     sidtd_field_forgery.json not found (optional; produced by backend\scripts\train_sidtd.py)"
}

if ($fail) { Write-Host 'Some models are missing or invalid.' -ForegroundColor Red; exit 1 }
Write-Host "All required models are in $Dest"
