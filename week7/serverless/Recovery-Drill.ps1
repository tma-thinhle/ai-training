[CmdletBinding()]
param(
    [string]$ConfigPath = (Join-Path $PSScriptRoot '../.runtime/week7-demo-serverless.lambda.json'),
    [string]$Python = 'python',
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
$configText = Get-Content -LiteralPath $ConfigPath -Raw
$config = $configText | ConvertFrom-Json
foreach ($field in @('stage', 'region', 'worker_source')) {
    if (-not $config.$field) { throw "Config is missing '$field'. Use the deployed SQS stack config." }
}
if ($config.stage -notmatch '^week7-demo-[a-z0-9-]{1,30}$') {
    throw 'Use a week7-demo staging stack for this drill.'
}
if (-not $DryRun) { Get-Command $Python -ErrorAction Stop | Out-Null }

function Invoke-DrillCommand([string[]]$Arguments) {
    if ($DryRun) {
        Write-Host "[PREVIEW ONLY] $Python -m week7.serverless.cloud $($Arguments -join ' ')"
        return
    }
    & $Python -m week7.serverless.cloud @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Cloud command failed (exit $LASTEXITCODE). Check the output above." }
}

function Show-Checklist {
    Write-Host @'
Worker recovery:
  1. Pause, wait for the 25-second drain, then create RELEASECHECK sprint 1 in the app.
  2. Confirm the job is queued. Arm interruption using that job ID.
  3. Resume. Save the worker error log after Jira for the same job ID.
  4. Allow about 12m30s for SQS redelivery. Check attempt 2 and Ready, then open the report.
Queue age alarm:
  Pause and create a job. Keep the source paused until CloudWatch records ALARM.
  Resume, then check BOTH the original job reaches Ready AND the alarm returns to OK.
You can combine both drills by arming interruption before resuming from ALARM.
For a short presentation, rehearse beforehand and keep job activity, logs and alarm history open.
Ready alone does not prove the alarm is OK. Opening a report alone does not prove uniqueness.
'@
    if ($script:drillJobId) { Write-Host "Job ID: $script:drillJobId" }
}

$previousConfig = $env:WEEK7_LAMBDA_CONFIG
$script:drillJobId = $null
$pausedByScript = $false
Push-Location (Join-Path $PSScriptRoot '../..')
try {
    $env:WEEK7_LAMBDA_CONFIG = $configText
    Write-Host "Recovery drill: $($config.stage) / $($config.region)"
    Write-Host 'Pause affects ALL jobs on this stack. Coordinate the demo window.'
    if ($config.url) { Write-Host "Workspace: $($config.url)" }
    if ($DryRun) { Write-Host 'PREVIEW MODE: no AWS commands or wait will run.' }
    Show-Checklist
    $done = $false
    while (-not $done) {
        Write-Host "`n1 Pause trigger + wait 25s | 2 Arm job interruption | 3 Resume trigger | 4 Checklist | 0 Exit"
        $choice = Read-Host 'Choose'
        try {
            switch ($choice) {
                '1' {
                    Invoke-DrillCommand -Arguments @('pause-worker')
                    if (-not $DryRun) {
                        $pausedByScript = $true
                        Write-Host 'Trigger disabled. Waiting 25 seconds for outstanding long polls...'
                        Start-Sleep -Seconds 25
                        Write-Host 'Now create RELEASECHECK sprint 1 in the app. Keep its queued job ID.'
                    }
                }
                '2' {
                    $candidate = (Read-Host 'Queued RELEASECHECK job ID').Trim()
                    if ($candidate -notmatch '^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$') {
                        throw 'Enter a UUID job ID copied from the queue.'
                    }
                    $candidate = $candidate.ToLowerInvariant()
                    Invoke-DrillCommand -Arguments @('interrupt-report', '--job-id', $candidate)
                    $script:drillJobId = $candidate
                    if (-not $DryRun) { Write-Host "Interruption armed for job $candidate. Resume when ready." }
                }
                '3' {
                    Invoke-DrillCommand -Arguments @('resume-worker')
                    $pausedByScript = $false
                    if (-not $DryRun) {
                        Write-Host 'Trigger enabled. Check job activity, worker logs and CloudWatch alarm history.'
                        if ($script:drillJobId) { Write-Host "Follow job $script:drillJobId; first redelivery takes about 12m30s." }
                    }
                }
                '4' { Show-Checklist }
                '0' { $done = $true }
                default { Write-Host 'Choose 0, 1, 2, 3 or 4.' }
            }
        }
        catch { Write-Warning $_.Exception.Message }
    }
}
finally {
    if ($pausedByScript) {
        Write-Warning 'This session paused the trigger and has not resumed it. Run this menu again and choose 3.'
        Write-Host 'Manual recovery with the same config: python -m week7.serverless.cloud resume-worker'
    }
    $env:WEEK7_LAMBDA_CONFIG = $previousConfig
    Pop-Location
}
