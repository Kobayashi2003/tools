[CmdletBinding()]
param(
    [ValidateSet('serve', 'demo', 'offline')][string]$Mode = 'serve',
    [switch]$NoBrowser
)
$ErrorActionPreference = 'Stop'
$uv = (Get-Command uv -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1).Source
if (!$uv) { throw 'Install uv and run uv sync --locked first.' }
$record = Join-Path $PSScriptRoot '.running.json'
if (Test-Path -LiteralPath $record) {
    $previous = Get-Content -Raw -LiteralPath $record | ConvertFrom-Json
    $priorProcess = Get-Process -Id $previous.pid -ErrorAction SilentlyContinue
    if ($priorProcess -and $priorProcess.StartTime.ToUniversalTime().Ticks.ToString() -eq $previous.started) {
        throw 'TeleFind is already running. Run .\stop.ps1 first.'
    }
}
$port = if ($Mode -eq 'demo') { 21001 } else { 21000 }
$listener = [System.Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, $port)
try { $listener.Start() } catch { throw "Port $port is in use. Stop the other listener first." } finally { $listener.Stop() }
Push-Location $PSScriptRoot
try {
    if (!(Test-Path -LiteralPath '.venv/Scripts/python.exe')) { throw 'Run uv sync --locked first.' }
    & $uv sync --locked --check
    if ($LASTEXITCODE) { throw 'Run uv sync --locked to install dependencies.' }
    $arguments = @('run', '--no-sync', 'python', '-m', 'app', $Mode, '--managed', '--no-browser')
    $worker = Start-Process -FilePath $uv -ArgumentList $arguments -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput '.server.log' -RedirectStandardError '.errors.log'
    $metadata = @{pid=$worker.Id;started=$worker.StartTime.ToUniversalTime().Ticks.ToString();port=$port}
    $metadata | ConvertTo-Json | Set-Content -LiteralPath $record
    $url = "http://127.0.0.1:$port/"
    for ($attempt=0; $attempt -lt 120; $attempt++) {
        if ($worker.HasExited) {
            Remove-Item -LiteralPath $record -ErrorAction SilentlyContinue
            throw "TeleFind stopped. Check .errors.log. $(Get-Content -LiteralPath '.errors.log' -Tail 1)"
        }
        try {
            $response = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 2
            if ($response.StatusCode -eq 200) {
                Write-Output "TeleFind is ready at $url"
                if (!$NoBrowser) { Start-Process -FilePath $url }
                return
            }
        } catch [System.Net.WebException], [System.Net.Http.HttpRequestException], [System.OperationCanceledException] { }
        Start-Sleep -Milliseconds 300
    }
    & (Join-Path $PSScriptRoot 'stop.ps1')
    throw 'Startup timed out. Check .errors.log and the proxy settings.'
} finally { Pop-Location }
