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
    --onefile `
    --name ClipTool `
    --add-binary "$ffmpeg;bin" `
    --add-binary "$ffprobe;bin" `
    clip_tool.py

if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller 打包失败，退出码：$LASTEXITCODE"
}

Write-Host "打包完成：dist\ClipTool.exe（单文件）"
