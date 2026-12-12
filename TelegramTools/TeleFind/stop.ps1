$ErrorActionPreference = 'Stop'
$record = Join-Path $PSScriptRoot '.running.json'
if (!(Test-Path -LiteralPath $record)) { Write-Output 'No managed TeleFind server.'; return }
$metadata = Get-Content -Raw -LiteralPath $record | ConvertFrom-Json
$worker = Get-Process -Id $metadata.pid -ErrorAction SilentlyContinue
Remove-Item -LiteralPath $record
if ($worker -and $worker.StartTime.ToUniversalTime().Ticks.ToString() -eq $metadata.started) {
    if (!$worker.WaitForExit(10000)) {
        if ($PSVersionTable.PSVersion.Major -lt 7) { throw 'Shutdown is pending. Check the server process.' }
        $worker.Kill($true)
        $worker.WaitForExit()
    }
}
Write-Output 'TeleFind stopped.'
