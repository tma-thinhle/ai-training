param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^[A-Za-z0-9][A-Za-z0-9.-]*$')]
    [string]$Ec2Host,

    [Parameter(Mandatory = $true)]
    [string]$PrivateKeyPath,

    [ValidateRange(1024, 65535)]
    [int]$LocalPort = 15432
)

$ErrorActionPreference = 'Stop'
$keyFile = Get-Item -LiteralPath $PrivateKeyPath
if ($keyFile.PSIsContainer) { throw 'PrivateKeyPath must name a file.' }
$sshCommand = Get-Command ssh -CommandType Application -ErrorAction Stop
Write-Host "Forwarding 127.0.0.1:$LocalPort to PostgreSQL on $Ec2Host. Keep this terminal open."
& $sshCommand.Source -i $keyFile.FullName -N -T `
    -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -o ServerAliveCountMax=3 `
    -L "127.0.0.1:${LocalPort}:127.0.0.1:5432" "ubuntu@$Ec2Host"
if ($LASTEXITCODE -ne 0) { throw "SSH tunnel exited with code $LASTEXITCODE." }
