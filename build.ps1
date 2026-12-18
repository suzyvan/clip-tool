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
    --name ClipTool `
    --add-binary "$ffmpeg;bin" `
    --add-binary "$ffprobe;bin" `
    clip_tool.py

if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller 打包失败，退出码：$LASTEXITCODE"
}

Copy-Item -LiteralPath "使用说明.txt" -Destination "dist\ClipTool\使用说明.txt" -Force
if (Test-Path -LiteralPath "licenses") {
    Get-ChildItem -LiteralPath "licenses" -File | ForEach-Object {
        Copy-Item -LiteralPath $_.FullName -Destination "dist\ClipTool" -Force
    }
}

Write-Host "打包完成：dist\ClipTool\ClipTool.exe"
