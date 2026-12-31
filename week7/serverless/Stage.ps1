[CmdletBinding(SupportsShouldProcess)]
param(
    [Parameter(Mandatory)][ValidateSet('registry','registry-config','restore-table','up','verify','down')][string]$Action,
    [Parameter(Mandatory)][ValidatePattern('^week7-demo-[a-z0-9-]{1,30}$')][string]$Stage,
    [Parameter(Mandatory)][ValidatePattern('^[0-9]{12}$')][string]$Account,
    [Parameter(Mandatory)][ValidatePattern('^[a-z0-9-]+$')][string]$Region,
    [string]$Profile,
    [string]$Repository,
    [string]$OidcProviderArn,
    [string]$OidcSubject,
    [string]$AlertEmail,
    [string]$ImageUri,
    [string]$Commit,
    [string]$OpenAISecretArn,
    [string]$Model,
    [int]$DailyMicroUSD,
    [int]$InputRate,
    [int]$OutputRate,
    [int]$EmbeddingRate,
    [string]$SourceConfig,
    [switch]$UseRestoredTable,
    [switch]$RemoveRestoredTable
)
$ErrorActionPreference = 'Stop'
$awsOptions = @('--region', $Region, '--no-cli-pager')
if ($Profile) { $awsOptions += @('--profile', $Profile) }

function Invoke-Aws {
    $result = & aws @awsOptions @args
    if ($LASTEXITCODE -ne 0) { throw "AWS CLI failed: $($args[0..1] -join ' ')." }
    $result
}

function Outputs($name) {
    $parsed = Invoke-Aws cloudformation describe-stacks --stack-name $name --output json | ConvertFrom-Json
    $result = @{}
    foreach ($entry in $parsed.Stacks[0].Outputs) { $result[$entry.OutputKey] = $entry.OutputValue }
    $result
}

if ((Invoke-Aws sts get-caller-identity --query Account --output text) -ne $Account) {
    throw 'The configured AWS identity does not match the specified account.'
}

$registry = "$Stage-registry"
$directory = Join-Path $PSScriptRoot '../.runtime'
$path = Join-Path $directory "$Stage.lambda.json"

function Save-Config($runtime) {
    $base = Outputs $registry
    if ($base.Stage -ne $Stage) { throw 'The deployment role belongs to a different stage.' }
    $config = [ordered]@{account=$Account; region=$Region; stage=$Stage; repository=$base.Repository; role=$base.Role}
    if ($runtime) {
        $config.url = $runtime.Url; $config.table = $runtime.Table
        $config.requester_secret = $runtime.RequesterSecret; $config.reviewer_secret = $runtime.ReviewerSecret
        $config.worker_source = $runtime.WorkerSource
    }
    New-Item -ItemType Directory -Force -Path $directory | Out-Null
    $json = $config | ConvertTo-Json -Compress
    [System.IO.File]::WriteAllText($path, $json, [System.Text.UTF8Encoding]::new($false))
    Write-Output "GitHub environment variable WEEK7_LAMBDA_CONFIG: $path"
}

function Check-Stage($operation) {
    $previous = $env:AWS_PROFILE
    $previousConfig = $env:WEEK7_LAMBDA_CONFIG
    try {
        if ($Profile) { $env:AWS_PROFILE = $Profile }
        $env:WEEK7_LAMBDA_CONFIG = Get-Content -Raw -LiteralPath $path
        $command = @('-m', 'week7.serverless.cloud', $operation)
        if ($Commit) { $command += @('--commit', $Commit) }
        & python @command
        if ($LASTEXITCODE -ne 0) { throw "Stage $operation failed." }
    } finally {
        $env:AWS_PROFILE = $previous
        $env:WEEK7_LAMBDA_CONFIG = $previousConfig
    }
}

switch ($Action) {
    'registry' {
        if (!$Repository -or !$OidcProviderArn) { throw 'Supply the GitHub repository and existing OIDC provider ARN.' }
        $parameters = @("StageName=$Stage", "GitHubRepository=$Repository", "OidcProviderArn=$OidcProviderArn")
        if ($OidcSubject) {
            $owner, $repo = $Repository -split '/', 2
            $pattern = '^repo:' + [regex]::Escape($owner) + '@[0-9]+/' + [regex]::Escape($repo) + '@[0-9]+:environment:week7-staging$'
            if ($OidcSubject -cnotmatch $pattern) {
                throw 'The OIDC subject must match this exact repository and the week7-staging environment, including both GitHub IDs.'
            }
            $parameters += "GitHubOidcSubject=$OidcSubject"
        }
        if ($PSCmdlet.ShouldProcess("$Account/$Region/$registry", 'Create ECR and deployment role')) {
            Invoke-Aws cloudformation deploy --template-file (Join-Path $PSScriptRoot 'registry.json') --stack-name $registry `
              --capabilities CAPABILITY_IAM --no-fail-on-empty-changeset `
              --parameter-overrides @parameters
            Save-Config $null
        }
    }
    'registry-config' {
        if ($PSCmdlet.ShouldProcess($path, 'Export configuration from the existing registry stack')) {
            Save-Config $null
        }
    }
    'up' {
        if (!$AlertEmail -or $Commit -cnotmatch '^[a-f0-9]{40}$' -or $ImageUri -cnotmatch '@sha256:[a-f0-9]{64}$') {
            throw 'Supply the alert email and immutable ECR image URI and commit printed by CI.'
        }
        $base = Outputs $registry
        if ($base.Stage -ne $Stage -or !$ImageUri.StartsWith("$Account.dkr.ecr.$Region.amazonaws.com/$($base.Repository)@sha256:")) {
            throw 'Image does not belong to this stage ECR repository.'
        }
        $parameters = @("ImageUri=$ImageUri", "AlertEmail=$AlertEmail", "Release=$Commit")
        if ($UseRestoredTable) { $parameters += "ExistingTable=$Stage-restored" }
        if ($OpenAISecretArn) {
            if (!$Model -or ($DailyMicroUSD -le 0) -or ($InputRate -le 0) -or ($OutputRate -le 0) -or ($EmbeddingRate -le 0)) {
                throw 'Paid model calls require explicit model, daily allowance, and pricing.'
            }
            $parameters += @("OpenAISecretArn=$OpenAISecretArn", "Model=$Model", "DailyMicroUSD=$DailyMicroUSD",
                "InputRate=$InputRate", "OutputRate=$OutputRate", "EmbeddingRate=$EmbeddingRate")
        }
        if ($PSCmdlet.ShouldProcess("$Account/$Region/$Stage", 'Provision Lambda and DynamoDB staging')) {
            if ($UseRestoredTable) {
                $stream = Invoke-Aws dynamodb describe-table --table-name "$Stage-restored" --query Table --output json | ConvertFrom-Json
                if (!$stream.StreamSpecification.StreamEnabled) {
                    Invoke-Aws dynamodb update-table --table-name "$Stage-restored" --stream-specification StreamEnabled=true,StreamViewType=NEW_IMAGE --output text | Out-Null
                    Invoke-Aws dynamodb wait table-exists --table-name "$Stage-restored"
                    $stream = Invoke-Aws dynamodb describe-table --table-name "$Stage-restored" --query Table --output json | ConvertFrom-Json
                }
                if (!$stream.LatestStreamLabel -or $stream.StreamSpecification.StreamViewType -notin @('NEW_IMAGE','NEW_AND_OLD_IMAGES')) {
                    throw 'The restored table requires an active stream that includes new images.'
                }
                $parameters += "ExistingStreamLabel=$($stream.LatestStreamLabel)"
            }
            Invoke-Aws cloudformation deploy --template-file (Join-Path $PSScriptRoot 'stack.json') --stack-name $Stage `
              --capabilities CAPABILITY_IAM --no-fail-on-empty-changeset --parameter-overrides @parameters
            $runtime = Outputs $Stage
            Save-Config $runtime
            Write-Output "Staging URL: $($runtime.Url). Confirm the SNS subscription."
            Check-Stage 'seed'
            Check-Stage 'verify'
        }
    }
    'verify' {
        Check-Stage 'verify'
    }
    'restore-table' {
        if (!$SourceConfig) { throw 'Supply the source deployment configuration file.' }
        $source = Get-Content -Raw -LiteralPath $SourceConfig | ConvertFrom-Json
        if ($source.account -ne $Account -or $source.region -ne $Region -or $source.stage -eq $Stage -or !$source.table) {
            throw 'Use a deployed source in the same account and region and a distinct target stage.'
        }
        $target = "$Stage-restored"
        if ($PSCmdlet.ShouldProcess("$Account/$Region/$target", 'Restore latest DynamoDB backup into a new table')) {
            Invoke-Aws dynamodb restore-table-to-point-in-time --source-table-name $source.table `
                --target-table-name $target --use-latest-restorable-time
            Invoke-Aws dynamodb wait table-exists --table-name $target
            Invoke-Aws dynamodb update-time-to-live --table-name $target --time-to-live-specification 'Enabled=true,AttributeName=ttl'
            Write-Output "Restored table $target. Run up with -UseRestoredTable to verify it through the app."
        }
    }
    'down' {
        Invoke-Aws cloudformation list-stack-resources --stack-name $Stage --query 'StackResourceSummaries[].[ResourceType,PhysicalResourceId]' --output table
        if ($WhatIfPreference) { return }
        if ((Read-Host "Type $Stage to permanently delete the demo database and both stacks") -cne $Stage) {
            throw 'Teardown cancelled.'
        }
        if ($PSCmdlet.ShouldProcess("$Account/$Region/$Stage", 'Delete staging and registry')) {
            Invoke-Aws cloudformation delete-stack --stack-name $Stage
            Invoke-Aws cloudformation wait stack-delete-complete --stack-name $Stage
            Invoke-Aws cloudformation delete-stack --stack-name $registry
            Invoke-Aws cloudformation wait stack-delete-complete --stack-name $registry
            if ($RemoveRestoredTable) {
                Invoke-Aws dynamodb delete-table --table-name "$Stage-restored"
                Invoke-Aws dynamodb wait table-not-exists --table-name "$Stage-restored"
            }
            Write-Output 'Check for manually restored tables and on-demand backups before closing the demo window.'
        }
    }
}
