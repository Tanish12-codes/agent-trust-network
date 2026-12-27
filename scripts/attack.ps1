# Run one attack on the running network, for example:
#   scripts\attack.ps1 impersonation
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("impersonation")]
    [string]$Name
)
. "$PSScriptRoot\setup.ps1"
& $Python -m "attacks.$Name"
exit $LASTEXITCODE
