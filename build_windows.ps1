$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = Join-Path $projectRoot ".venv\Scripts\python.exe"

if (-not (Test-Path -LiteralPath $python)) {
    python -m venv (Join-Path $projectRoot ".venv")
}

& $python -m pip install -r (Join-Path $projectRoot "requirements.txt")
if ($LASTEXITCODE -ne 0) { throw "依赖安装失败，退出码：$LASTEXITCODE" }
& $python (Join-Path $projectRoot "tools\generate_audio.py")
if ($LASTEXITCODE -ne 0) { throw "音效生成失败，退出码：$LASTEXITCODE" }
& $python -m pytest (Join-Path $projectRoot "tests") -q
if ($LASTEXITCODE -ne 0) { throw "自动测试失败，退出码：$LASTEXITCODE" }
& $python (Join-Path $projectRoot "main.py") --smoke-test
if ($LASTEXITCODE -ne 0) { throw "冒烟测试失败，退出码：$LASTEXITCODE" }

$assetSource = Join-Path $projectRoot "assets"
$entryPoint = Join-Path $projectRoot "main.py"
Push-Location $projectRoot
try {
    & $python -m PyInstaller `
        --noconfirm `
        --clean `
        --windowed `
        --onedir `
        --name "NeonSortiePython" `
        --add-data "$assetSource;assets" `
        $entryPoint
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller 打包失败，退出码：$LASTEXITCODE" }
}
finally {
    Pop-Location
}

$output = Join-Path $projectRoot "dist\NeonSortiePython\NeonSortiePython.exe"
if (-not (Test-Path -LiteralPath $output)) {
    throw "打包失败：未生成 $output"
}
$distributionRoot = Split-Path -Parent $output
Copy-Item -LiteralPath (Join-Path $projectRoot "RUN_INSTRUCTIONS_CN.txt") -Destination $distributionRoot -Force
Copy-Item -LiteralPath (Join-Path $projectRoot "LaunchGame.bat") -Destination $distributionRoot -Force
Write-Host "构建完成：$output"
