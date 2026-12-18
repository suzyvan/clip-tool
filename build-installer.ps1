param(
    [string]$Iscc = "ISCC.exe"
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath "dist\ClipWave\ClipWave.exe" -PathType Leaf)) {
    throw "请先运行 build.ps1 生成 dist\ClipWave。"
}

& $Iscc "installer.iss"
if ($LASTEXITCODE -ne 0) {
    throw "Inno Setup 编译失败，退出码：$LASTEXITCODE"
}

Write-Host "安装包生成完成：dist\installer\ClipWave-Setup-1.0.0.exe"
