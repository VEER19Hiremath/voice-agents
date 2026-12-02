# One-time setup for Call Flow Students. Plain Python and pip, no uv.
#
#   powershell -ExecutionPolicy Bypass -File setup.ps1
#
# Safe to run again: venv reuses an existing .venv and pip skips what is
# already installed. It never overwrites an .env.local that already exists.

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host "1/4  Creating the virtual environment in .venv"
python -m venv .venv

$py = ".\.venv\Scripts\python.exe"

Write-Host "2/4  Installing packages from requirements.txt (a few hundred MB)"
& $py -m pip install --upgrade pip --quiet
& $py -m pip install -r requirements.txt

Write-Host "3/4  Checking .env.local"
if (-not (Test-Path ".env.local")) {
    Copy-Item ".env.example" ".env.local"
    Write-Host "     Created .env.local - open it and paste your SARVAM_API_KEY"
} else {
    Write-Host "     .env.local already exists, left untouched"
}

Write-Host "4/4  Verifying the install"
& $py -c "import livekit.plugins.sarvam, dotenv; print('     packages import fine')"

Write-Host ""
Write-Host "Done. Talk to the agent with:"
Write-Host "    .\.venv\Scripts\python.exe agent.py console"
