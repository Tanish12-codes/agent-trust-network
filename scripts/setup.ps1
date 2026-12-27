# Used by the other scripts. Sets $Python to a virtual environment outside the
# repo, and installs requirements.txt into it when that file has changed.

$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
$DataDir = $env:ATN_DATA_DIR
if (-not $DataDir) { $DataDir = Join-Path $HOME ".agent-trust-network" }
$Venv = Join-Path $DataDir "venv"
$Python = Join-Path $Venv "Scripts\python.exe"

if (-not (Test-Path $Python)) {
    Write-Host "Creating a virtual environment in $Venv"
    python -m venv $Venv
    if ($LASTEXITCODE -ne 0) { throw "Could not create it. Is Python 3.11 or newer installed?" }
}

$Wanted = Join-Path $Repo "requirements.txt"
$Installed = Join-Path $Venv "installed-requirements.txt"
$UpToDate = (Test-Path $Installed) -and
    ((Get-FileHash $Wanted).Hash -eq (Get-FileHash $Installed).Hash)
if (-not $UpToDate) {
    Write-Host "Installing requirements.txt"
    & $Python -m pip install --quiet --disable-pip-version-check -r $Wanted
    if ($LASTEXITCODE -ne 0) { throw "pip could not install the requirements" }
    Copy-Item $Wanted $Installed
}
Set-Location $Repo
