$ErrorActionPreference = 'Stop'

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Workspace = Join-Path $Root 'workspace'
$PidFile = Join-Path $Workspace 'cockpit.pid'
$Port = 5710
$Stopped = $false

function Stop-NodeProcessById {
  param([string]$PidText)
  $id = 0
  if (![int]::TryParse(($PidText | ForEach-Object { "$_".Trim() }), [ref]$id)) {
    return
  }
  if ($id -le 100) {
    return
  }
  $process = Get-Process -Id $id -ErrorAction SilentlyContinue
  if ($process -and $process.ProcessName -eq 'node') {
    Stop-Process -Id $id -Force -ErrorAction SilentlyContinue
    $script:Stopped = $true
  }
}

if (Test-Path -LiteralPath $PidFile) {
  Stop-NodeProcessById (Get-Content -Raw -LiteralPath $PidFile)
  Remove-Item -LiteralPath $PidFile -Force -ErrorAction SilentlyContinue
}

try {
  $owners = @()
  $lines = & netstat -ano -p tcp 2>$null
  foreach ($line in $lines) {
    if ($line -match "^\s*TCP\s+\S+:$Port\s+\S+\s+LISTENING\s+(\d+)\s*$") {
      $owners += [int]$matches[1]
    }
  }
  foreach ($owner in ($owners | Select-Object -Unique)) {
    Stop-NodeProcessById "$owner"
  }
} catch {
}

if ($Stopped) {
  Write-Output 'Cockpit stopped.'
} else {
  Write-Output 'Cockpit was not running.'
}
exit 0
