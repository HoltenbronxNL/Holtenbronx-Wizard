# Maakt (of verwijdert) een Windows-taak die de PS4-uploader periodiek laat draaien.
# Gebruik in PowerShell:
#   powershell -ExecutionPolicy Bypass -File tools\ps4_uploader_task.ps1
#   powershell -ExecutionPolicy Bypass -File tools\ps4_uploader_task.ps1 -IntervalMinutes 30
#   powershell -ExecutionPolicy Bypass -File tools\ps4_uploader_task.ps1 -Remove
param(
    [int]$IntervalMinutes = 15,
    [string]$Config = "",
    [switch]$Remove
)

$ErrorActionPreference = "Stop"
$taskName = "Holtenbronx PS4 Uploader"
$repoRoot = Split-Path -Parent $PSScriptRoot
$script = Join-Path $PSScriptRoot "ps4_uploader.py"
if (-not $Config) {
    $Config = Join-Path $repoRoot "ps4-uploader.json"
}

if ($Remove) {
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "Taak '$taskName' verwijderd."
    exit 0
}

if (-not (Test-Path $script)) {
    throw "ps4_uploader.py niet gevonden: $script"
}
$launcher = Get-Command pyw.exe -ErrorAction SilentlyContinue
if (-not $launcher) { $launcher = Get-Command py.exe -ErrorAction SilentlyContinue }
if (-not $launcher) { $launcher = Get-Command pythonw.exe -ErrorAction SilentlyContinue }
if (-not $launcher) { $launcher = Get-Command python.exe -ErrorAction SilentlyContinue }
if (-not $launcher) {
    throw "Python 3 niet gevonden. Installeer Python en probeer opnieuw."
}
$python = $launcher.Source
$arguments = if ($launcher.Name -like "py*.exe") {
    "-3 `"$script`" --once --config `"$Config`""
} else {
    "`"$script`" --once --config `"$Config`""
}

$action = New-ScheduledTaskAction -Execute $python -Argument $arguments -WorkingDirectory $repoRoot
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) `
    -RepetitionInterval (New-TimeSpan -Minutes $IntervalMinutes) `
    -RepetitionDuration (New-TimeSpan -Days 3650)
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries

Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings `
    -Description "Houdt de PS4-map in sync met de nieuwste GitHub-release van de Holtenbronx Wizard." -Force | Out-Null

Write-Host "Taak '$taskName' ingesteld: elke $IntervalMinutes minuten."
Write-Host "Config: $Config"
