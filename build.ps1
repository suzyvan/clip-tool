param(
    [Parameter(Mandatory = $true)]
    [string]$FfmpegDir
)

$ErrorActionPreference = "Stop"
$ffmpeg = Join-Path $FfmpegDir "ffmpeg.exe"
$ffprobe = Join-Path $FfmpegDir "ffprobe.exe"

if (-not (Test-Path -LiteralPath $ffmpeg -PathType Leaf)) {
    throw "未找到 ffmpeg.exe：$ffmpeg"
}
if (-not (Test-Path -LiteralPath $ffprobe -PathType Leaf)) {
    throw "未找到 ffprobe.exe：$ffprobe"
}

python -m PyInstaller `
    --noconfirm `
    --clean `
    --windowed `
    --onedir `
    --name ClipWave `
    --add-binary "$ffmpeg;bin" `
    --add-binary "$ffprobe;bin" `
    clipwave.py

if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller 打包失败，退出码：$LASTEXITCODE"
}

Write-Host "打包完成：dist\ClipWave\ClipWave.exe"
