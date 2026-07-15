$ErrorActionPreference = 'Stop'

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Cockpit = Join-Path $Root 'cockpit'
$Workspace = Join-Path $Root 'workspace'
$PidFile = Join-Path $Workspace 'cockpit.pid'
$Port = 5710

New-Item -ItemType Directory -Force -Path $Workspace | Out-Null

function Get-NodeProcessById {
  param([string]$PidText)
  $id = 0
  if (![int]::TryParse(($PidText | ForEach-Object { "$_".Trim() }), [ref]$id)) {
    return $null
  }
  if ($id -le 100) {
    return $null
  }
  $process = Get-Process -Id $id -ErrorAction SilentlyContinue
  if ($process -and $process.ProcessName -eq 'node') {
    return $process
  }
  return $null
}

function Get-PortOwners {
  $owners = @()
  $lines = & netstat -ano -p tcp 2>$null
  foreach ($line in $lines) {
    if ($line -match "^\s*TCP\s+\S+:$Port\s+\S+\s+LISTENING\s+(\d+)\s*$") {
      $owners += [int]$matches[1]
    }
  }
  return @($owners | Select-Object -Unique)
}

function Test-PortOpen {
  $client = New-Object Net.Sockets.TcpClient
  try {
    $async = $client.BeginConnect('127.0.0.1', $Port, $null, $null)
    if (!$async.AsyncWaitHandle.WaitOne(250, $false)) {
      return $false
    }
    $client.EndConnect($async)
    return $client.Connected
  } catch {
    return $false
  } finally {
    $client.Close()
  }
}

if (Test-Path -LiteralPath $PidFile) {
  $oldPid = Get-Content -Raw -LiteralPath $PidFile
  $oldProcess = Get-NodeProcessById $oldPid
  if ($oldProcess) {
    Write-Output "Cockpit already running. PID=$($oldProcess.Id)"
    Write-Output "URL: http://localhost:$Port/"
    exit 0
  }
  Remove-Item -LiteralPath $PidFile -Force -ErrorAction SilentlyContinue
}

$owners = Get-PortOwners
if ($owners.Count -gt 0) {
  $ownerList = ($owners -join ', ')
  Write-Output "Port $Port is already in use by PID=$ownerList."
  Write-Output "Run stop_cockpit.bat first if this is the old cockpit."
  exit 1
}

$machinePath = [Environment]::GetEnvironmentVariable('Path', 'Machine')
$userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
[Environment]::SetEnvironmentVariable('PATH', $null, 'Process')
[Environment]::SetEnvironmentVariable('Path', ($machinePath + ';' + $userPath), 'Process')

$node = 'C:\Program Files\nodejs\node.exe'
if (!(Test-Path -LiteralPath $node)) {
  $node = (Get-Command node -ErrorAction Stop).Source
}

Remove-Item -LiteralPath $PidFile -Force -ErrorAction SilentlyContinue

$process = Start-Process -WindowStyle Hidden -FilePath $node -ArgumentList 'server.js' -WorkingDirectory $Cockpit -PassThru
$deadline = (Get-Date).AddSeconds(8)

while ((Get-Date) -lt $deadline) {
  if ($process.HasExited) {
    break
  }

  if (Test-Path -LiteralPath $PidFile) {
    $pidText = Get-Content -Raw -LiteralPath $PidFile
    $nodeProcess = Get-NodeProcessById $pidText
    if ($nodeProcess -and (Test-PortOpen)) {
      Write-Output "$($nodeProcess.Id)"
      Write-Output "Cockpit started."
      Write-Output "URL: http://localhost:$Port/"
      Write-Output "Launcher: http://localhost:$Port/"
      Write-Output "Stage 1-5: http://localhost:$Port/stage5"
      Write-Output "Stage 6-8: http://localhost:$Port/stage6"
      exit 0
    }
  }

  Start-Sleep -Milliseconds 250
}

if ($process.HasExited) {
  Write-Output "Failed to start cockpit. Node exited with code $($process.ExitCode)."
} else {
  Write-Output "Failed to confirm cockpit startup on port $Port."
}
exit 1
