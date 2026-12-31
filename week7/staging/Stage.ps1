[CmdletBinding(SupportsShouldProcess)]
param(
    [Parameter(Mandatory)][ValidateSet('up','verify','snapshot','down')][string]$Action,
    [Parameter(Mandatory)][ValidatePattern('^week7-demo-[a-z0-9-]+$')][string]$Stack,
    [Parameter(Mandatory)][ValidatePattern('^[0-9]{12}$')][string]$Account,
    [Parameter(Mandatory)][ValidatePattern('^[a-z0-9-]+$')][string]$Region,
    [string]$Site,
    [string]$HostedZoneId,
    [string]$Repository,
    [string]$OidcProviderArn,
    [string]$AlertEmail,
    [ValidateRange(30,3600)][int]$QueueThreshold = 180,
    [string]$RestoreSnapshot,
    [string]$SourceConfig,
    [string]$Profile
)
$ErrorActionPreference = 'Stop'
$awsOptions = @('--region', $Region, '--no-cli-pager')
if ($Profile) { $awsOptions += @('--profile', $Profile) }

function Invoke-Aws {
    $result = & aws @awsOptions @args
    if ($LASTEXITCODE -ne 0) { throw "AWS CLI failed: $($args[0..1] -join ' ')." }
    $result
}

$actual = Invoke-Aws sts get-caller-identity --query Account --output text
if ($actual -ne $Account) { throw "Wrong AWS account. Expected $Account, received $actual." }

$runtime = Join-Path $PSScriptRoot '../.runtime'
$configPath = Join-Path $runtime "$Stack.aws.json"

function Get-StackOutputs {
    $result = Invoke-Aws cloudformation describe-stacks --stack-name $Stack --output json | ConvertFrom-Json
    $outputs = @{}
    foreach ($entry in $result.Stacks[0].Outputs) { $outputs[$entry.OutputKey] = $entry.OutputValue }
    $outputs
}

switch ($Action) {
    'up' {
        if (!$Site -or !$Repository -or !$OidcProviderArn -or !$AlertEmail) {
            throw 'Supply Site, Repository, OidcProviderArn and AlertEmail.'
        }
        if ([bool]$RestoreSnapshot -ne [bool]$SourceConfig) { throw 'Provide both RestoreSnapshot and SourceConfig.' }
        $parameters = @("Site=$Site", "GitHubRepository=$Repository", "GitHubOidcProviderArn=$OidcProviderArn",
                        "AlertEmail=$AlertEmail", "QueueThreshold=$QueueThreshold")
        if ($HostedZoneId) { $parameters += "HostedZoneId=$HostedZoneId" }
        if ($RestoreSnapshot) {
            $source = Get-Content -Raw -LiteralPath $SourceConfig | ConvertFrom-Json
            if ($source.account -ne $Account -or $source.region -ne $Region -or $source.stack -eq $Stack) {
                throw 'Restore into a different demo stack in the same account and region.'
            }
            $parameters += @("RestoreSnapshot=$RestoreSnapshot", "SourceAdminSecret=$($source.admin_secret)",
                "SourceRuntimeSecret=$($source.runtime_secret)", "SourceRequesterSecret=$($source.requester_secret)",
                "SourceReviewerSecret=$($source.reviewer_secret)")
        }
        if ($PSCmdlet.ShouldProcess("$Account/$Region/$Stack", 'Provision staging')) {
            Invoke-Aws cloudformation deploy --template-file (Join-Path $PSScriptRoot 'stack.json') --stack-name $Stack `
              --capabilities CAPABILITY_IAM --no-fail-on-empty-changeset --parameter-overrides @parameters
            $out = Get-StackOutputs
            New-Item -ItemType Directory -Force -Path $runtime | Out-Null
            [ordered]@{
                account=$Account; region=$Region; stack=$Stack; site=$out.Site; public_ip=$out.PublicIp; restored=[bool]$RestoreSnapshot
                host=$out.Host; repository=$out.Repository; deploy_role=$out.DeployRole; db_host=$out.DbHost
                admin_secret=$out.AdminSecret; runtime_secret=$out.RuntimeSecret; requester_secret=$out.RequesterSecret
                reviewer_secret=$out.ReviewerSecret; log_group=$out.LogGroup
            } | ConvertTo-Json -Compress | Set-Content -Encoding utf8NoBOM -LiteralPath $configPath
            if (!$HostedZoneId) { Write-Output "Set DNS $($out.Site) to $($out.PublicIp)." }
            Write-Output "GitHub environment config: $configPath"
        }
    }
    'verify' {
        $out = Get-StackOutputs
        $ready = Invoke-RestMethod -Uri "https://$($out.Site)/readyz" -TimeoutSec 15
        $ready | ConvertTo-Json
        $env:WEEK7_STAGE_CONFIG = Get-Content -Raw -LiteralPath $configPath
        $priorProfile = $env:AWS_PROFILE
        try {
            if ($Profile) { $env:AWS_PROFILE = $Profile }
            python -m week7.staging.remote verify
            if ($LASTEXITCODE -ne 0) { throw 'Staging report verification failed.' }
        } finally {
            $env:AWS_PROFILE = $priorProfile
            Remove-Item Env:WEEK7_STAGE_CONFIG -ErrorAction SilentlyContinue
        }
    }
    'snapshot' {
        $out = Get-StackOutputs
        $id = "$Stack-$(Get-Date -Format yyyyMMddHHmmss)"
        if ($PSCmdlet.ShouldProcess("$Account/$Region/$($out.Database)", "Create and wait for snapshot $id")) {
            Invoke-Aws rds create-db-snapshot --db-instance-identifier $out.Database --db-snapshot-identifier $id --query 'DBSnapshot.DBSnapshotIdentifier' --output text
            Invoke-Aws rds wait db-snapshot-available --db-snapshot-identifier $id
            Write-Output "Snapshot $id remains until separately deleted."
        }
    }
    'down' {
        Invoke-Aws cloudformation list-stack-resources --stack-name $Stack --query 'StackResourceSummaries[].[ResourceType,PhysicalResourceId]' --output table
        if ($WhatIfPreference) { return }
        if ((Read-Host "Type $Stack to permanently delete its staging database and resources") -cne $Stack) {
            throw 'Teardown cancelled.'
        }
        if ($PSCmdlet.ShouldProcess("$Account/$Region/$Stack", 'Delete demo stack')) {
            Invoke-Aws cloudformation delete-stack --stack-name $Stack
            Invoke-Aws cloudformation wait stack-delete-complete --stack-name $Stack
            Invoke-Aws rds describe-db-snapshots --snapshot-type manual --query "DBSnapshots[?starts_with(DBSnapshotIdentifier, '$Stack-')].[DBSnapshotIdentifier,Status]" --output table
            Write-Output 'Review retained snapshots and remove the staging DNS record if it was created separately.'
        }
    }
}
