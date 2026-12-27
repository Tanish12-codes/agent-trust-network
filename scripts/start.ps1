# Start the network and four agents in mock mode. No API key is needed.
. "$PSScriptRoot\setup.ps1"
& $Python -m scripts.start
exit $LASTEXITCODE
