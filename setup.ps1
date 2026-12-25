# ConductorSBN - set up a fresh clone on a Windows PC.
#
#   powershell -ExecutionPolicy Bypass -File setup.ps1              everything
#   powershell -ExecutionPolicy Bypass -File setup.ps1 -SkipStems   without YouTube -> Stems
#
# Safe to rerun: finished steps are skipped.
param([switch]$SkipStems)

Set-Location $PSScriptRoot
$venvPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
$stemsPython = Join-Path $PSScriptRoot "python_env\python.exe"

function Assert-Step([string]$What) {
    if ($LASTEXITCODE -ne 0) {
        Write-Host "`n[FAILED] $What (exit code $LASTEXITCODE)" -ForegroundColor Red
        exit 1
    }
}

Write-Host "`n[1/3] App environment (.venv)" -ForegroundColor Cyan
if (-not (Test-Path $venvPython)) {
    $found = $false
    if (Get-Command py -ErrorAction SilentlyContinue) {
        py -3.13 -c "import struct,sys; sys.exit(struct.calcsize('P') != 8)"
        $found = ($LASTEXITCODE -eq 0)
    }
    if (-not $found) {
        Write-Host "64-bit Python 3.13 is required. Install it, open a new terminal, and rerun:" -ForegroundColor Red
        Write-Host "    winget install --id Python.Python.3.13 --exact"
        exit 1
    }
    py -3.13 -m venv .venv
    Assert-Step "Creating .venv"
}
& $venvPython -m pip install --disable-pip-version-check --prefer-binary -r requirements-lock.txt
Assert-Step "Installing requirements-lock.txt"

Write-Host "`n[2/3] YouTube -> Stems environment (python_env)" -ForegroundColor Cyan
if ($SkipStems) {
    Write-Host "Skipped (-SkipStems)."
} else {
    # The import check also catches an earlier run that was interrupted.
    $ready = $false
    if (Test-Path $stemsPython) {
        & $stemsPython -c "import importlib.util as u,sys; sys.exit(any(u.find_spec(m) is None for m in ('torch','torchaudio','demucs','librosa','soundfile','yt_dlp','deno','static_ffmpeg')))"
        $ready = ($LASTEXITCODE -eq 0)
    }
    if ($ready) {
        Write-Host "Already built."
    } else {
        & $venvPython setup_python_env.py
        Assert-Step "Building python_env"
    }
    # Downloads ffmpeg on first use, so the first song does not have to.
    & $stemsPython -c "import static_ffmpeg; static_ffmpeg.add_paths()"
    Assert-Step "Downloading ffmpeg"
}

Write-Host "`n[3/3] Checking" -ForegroundColor Cyan
& $venvPython tools\check_setup.py
Assert-Step "Setup check"

Write-Host "`nStart the app with:" -ForegroundColor Green
Write-Host "    .venv\Scripts\python.exe web_main.py       (browser)"
Write-Host "    .venv\Scripts\python.exe desktop_main.py   (native window)"
